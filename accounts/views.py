"""Sign-in endpoints. Magic-link rules are in accounts/magic_links.py; the other
ways in (guest, developer, Google, site handoff) are in accounts/access.py."""
import json
import logging

from django.conf import settings
from django.contrib.auth import login, logout
from django.http import Http404, HttpResponse, HttpResponseRedirect, JsonResponse
from django.shortcuts import render
from django.urls import reverse
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_http_methods, require_POST

from accounts import access, google, handoff, magic_links

logger = logging.getLogger("accounts")

MAX_REQUEST_BYTES = 2048


def see_other(name, query=""):
    response = HttpResponseRedirect(reverse(name) + query)
    response.status_code = 303
    return response


def error(code, status):
    return JsonResponse({"error": code}, status=status)


def not_signed_in(request):
    # Used by the simulation's API too, so main.js handles expiry the same way.
    code = "session_expired" if settings.SESSION_COOKIE_NAME in request.COOKIES else "not_authenticated"
    return error(code, 401)


def public_base_url(request):
    # Set DJANGO_PUBLIC_BASE_URL behind a proxy; locally the (validated) Host header is fine.
    base = settings.PUBLIC_BASE_URL or f"{request.scheme}://{request.get_host()}"
    return base + settings.URL_PREFIX


# ---------- Magic links (the team's original sign-in) ----------

@require_POST
@never_cache
def request_link(request):
    """API #8. Always 204 for a valid address, approved or not."""
    if not settings.MAGIC_LINKS_ENABLED:
        raise Http404
    if len(request.body) > MAX_REQUEST_BYTES:
        return error("invalid_request", 400)
    try:
        data = json.loads(request.body)
    except (ValueError, UnicodeDecodeError):
        return error("invalid_request", 400)
    email = magic_links.normalize_email(data.get("email") if isinstance(data, dict) else None)
    if email is None:
        return error("invalid_email", 400)
    if not magic_links.allow_link_request(email, magic_links.client_ip(request)):
        return error("rate_limited", 429)
    if magic_links.is_allowed(email):
        magic_links.issue_link(email, public_base_url(request))
    return HttpResponse(status=204)


@require_http_methods(["GET", "POST"])
@never_cache
def verify(request):
    # GET only shows the Continue button. Email scanners open links before
    # students do, so only the POST may use the token.
    if request.method == "GET":
        token = request.GET.get("token", "")
        if not magic_links.TOKEN_PATTERN.match(token):
            return see_other("home", "?link=expired")
        return render(request, "verify.html", {"token": token})

    user = magic_links.consume_token(request.POST.get("token"))
    if user is None:
        return see_other("home", "?link=expired")
    login(request, user)  # also rotates the session ID
    return see_other("main")


# ---------- Guest: "Try the demo" ----------

@require_POST
@never_cache
def guest_login(request):
    if not settings.GUEST_ACCESS_ENABLED:
        raise Http404
    if request.user.is_authenticated:
        return see_other("main")
    if not access.guest_allowed(magic_links.client_ip(request)):
        return see_other("home", "?signin=busy")
    access.sign_in_guest(request)
    return see_other("main")


# ---------- Developer: a passcode opens the admin account ----------

@require_http_methods(["GET", "POST"])
@never_cache
def dev_login(request):
    if not settings.DEV_LOGIN_CODE:
        raise Http404
    if request.method == "GET":
        return render(request, "dev-login.html", {})
    if access.developer_locked():
        return render(request, "dev-login.html", {"problem": "locked"}, status=429)
    if not access.code_matches(request.POST.get("code")):
        access.note_wrong_code()
        return render(request, "dev-login.html", {"problem": "wrong"}, status=403)
    if access.sign_in(request, access.DEVELOPER_EMAIL, make_admin=True) is None:
        return render(request, "dev-login.html", {"problem": "wrong"}, status=403)
    logger.warning("Developer sign-in used")
    return see_other("main")


# ---------- Google ----------

@require_GET
@never_cache
def google_start(request):
    if not google.enabled():
        raise Http404
    return HttpResponseRedirect(google.authorization_url(request))


@require_GET
@never_cache
def google_callback(request):
    if not google.enabled():
        raise Http404
    expected_state = request.session.pop(google.STATE_KEY, None)
    code = request.GET.get("code")
    if request.GET.get("error") or not code or not expected_state or request.GET.get("state") != expected_state:
        return see_other("home", "?signin=failed")
    try:
        claims = google.exchange_code(request, code)
    except Exception:
        logger.exception("Google token exchange failed")
        return see_other("home", "?signin=failed")
    email = magic_links.normalize_email(claims.get("email"))
    if email is None or claims.get("email_verified") not in (True, "true", "True"):
        return see_other("home", "?signin=failed")
    if access.sign_in(request, email) is None:
        return see_other("home", "?signin=failed")
    return see_other("main")


# ---------- Handed over by the site this app sits inside ----------

@require_GET
@never_cache
def site_handoff(request):
    email = handoff.redeem(request.GET.get("token", ""))
    if email is None or access.sign_in(request, email) is None:
        return see_other("home", "?link=expired")
    return see_other("main")


@require_GET
def old_login_page(request):
    """The earlier demo's sign-in address. Links to it still exist."""
    return see_other("home")


# ---------- Session ----------

@require_POST
@never_cache
def logout_view(request):
    """API #7."""
    logout(request)
    return HttpResponse(status=204)


@require_GET
@never_cache
def me(request):
    """API #1. Doesn't count as activity (polling must not keep a session alive)."""
    if not request.user.is_authenticated:
        return not_signed_in(request)
    return JsonResponse({"email": request.user.email, "label": access.label_for(request.user)})


@require_POST
@never_cache
def session_ping(request):
    """API #9. Restarts the 15-minute idle timer."""
    if not request.user.is_authenticated:
        return not_signed_in(request)
    request.session.modified = True
    return HttpResponse(status=204)
