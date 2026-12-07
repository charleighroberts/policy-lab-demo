"""Ways into the demo that are not a DSU magic link: guest, developer, Google, site handoff.

Every one of them ends in sign_in(), which is the only place accounts are
created for these routes.
"""
import logging
import secrets
from datetime import timedelta

from django.conf import settings
from django.contrib.auth import login
from django.core.cache import cache
from django.utils import timezone
from django.utils.crypto import constant_time_compare

from accounts.models import User

logger = logging.getLogger("accounts")

GUEST_DOMAIN = "guest.policylab.invalid"  # .invalid can never be a real mailbox
DEVELOPER_EMAIL = "developer@policylab.invalid"
MAX_WRONG_CODES = 10
LOCK_SECONDS = 600


def is_guest(user):
    return user.email.endswith("@" + GUEST_DOMAIN)


def label_for(user):
    """What the page header shows in place of a made-up address."""
    if is_guest(user):
        return "Guest"
    if user.email == DEVELOPER_EMAIL:
        return "Developer"
    return user.email


def sign_in(request, email, make_admin=False):
    """Sign in as this address, creating the account on a first visit.
    Returns the user, or None when the account has been switched off."""
    user = User.objects.filter(email=email).first()
    if user is None:
        user = User.objects.create_user(email)
    if not user.is_active:
        return None
    if (make_admin or email in settings.ADMIN_EMAILS) and not user.is_superuser:
        user.is_staff = user.is_superuser = True
        user.save(update_fields=["is_staff", "is_superuser"])
    login(request, user)  # also rotates the session ID
    return user


# ---------- Guest ----------

def guest_allowed(ip):
    """Caps how many guest accounts one address can make in an hour."""
    key = f"guest-accounts:{ip}"
    count = cache.get_or_set(key, 0, 3600)
    if count >= settings.GUEST_ACCOUNTS_PER_HOUR:
        return False
    cache.incr(key)
    return True


def sign_in_guest(request):
    """A fresh throwaway account for this visitor. Old guest accounts are cleared out here."""
    cutoff = timezone.now() - timedelta(days=settings.GUEST_ACCOUNT_DAYS)
    User.objects.filter(email__endswith="@" + GUEST_DOMAIN, date_joined__lt=cutoff).delete()
    return sign_in(request, f"guest-{secrets.token_hex(8)}@{GUEST_DOMAIN}")


# ---------- Developer ----------

def developer_locked():
    return cache.get("dev-login-wrong", 0) >= MAX_WRONG_CODES


def note_wrong_code():
    cache.get_or_set("dev-login-wrong", 0, LOCK_SECONDS)
    count = cache.incr("dev-login-wrong")
    logger.warning("Developer sign-in: wrong passcode (%s of %s)", count, MAX_WRONG_CODES)


def code_matches(value):
    return bool(settings.DEV_LOGIN_CODE) and constant_time_compare(value or "", settings.DEV_LOGIN_CODE)
