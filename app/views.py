"""Sign-in page and health views. Sign-in endpoints are in accounts/views.py,
simulation pages in simulation/views.py."""
import os

from django.conf import settings
from django.http import JsonResponse
from django.shortcuts import render
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.decorators.http import require_GET

from accounts import google

SIGN_IN_MESSAGES = {
    "failed": "Google sign-in was cancelled or couldn't be checked. Please try again.",
    "busy": "Too many demo sessions were started from your network. Please try again in an hour.",
}


@require_GET
@never_cache
@ensure_csrf_cookie
def home(request):
    return render(request, "index.html", {
        "magic_links": settings.MAGIC_LINKS_ENABLED,
        "guest_access": settings.GUEST_ACCESS_ENABLED,
        "google": google.enabled(),
        "dev_login": bool(settings.DEV_LOGIN_CODE),
        "message": SIGN_IN_MESSAGES.get(request.GET.get("signin"), ""),
    })


@require_GET
@never_cache
@ensure_csrf_cookie
def check_email_page(request):
    return render(request, "check-email.html")


@require_GET
@never_cache
def api_status(request):
    return JsonResponse({"status": "available"})


@require_GET
@never_cache
def health(request):
    return JsonResponse({"status": "ok", "version": os.environ.get("APP_VERSION", "development")})
