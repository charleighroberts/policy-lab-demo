"""Magic-link sign-in: allowlist, rate limits, issuing and using links.

How the whole flow works: docs/ISSUE-19-MAGIC-LINK-LOGIN.md
"""
import hashlib
import logging
import re
import secrets
from datetime import timedelta

from django.conf import settings
from django.core import mail
from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from django.db import transaction
from django.utils import timezone
from django.utils.crypto import salted_hmac

from accounts.models import LinkRequest, LoginToken, User

logger = logging.getLogger(__name__)

# Exact match only, so evildsu.edu and x.dsu.edu are rejected.
ALLOWED_DOMAINS = frozenset({"dsu.edu", "trojans.dsu.edu"})

LINK_LIFETIME = timedelta(minutes=15)
RECORD_RETENTION = timedelta(days=1)  # longest rate-limit window
EMAIL_LIMITS = (
    (timedelta(seconds=60), 1),
    (timedelta(minutes=5), 3),
    (timedelta(days=1), 20),
)
# Looser than per-email because students on campus share an IP.
IP_LIMITS = ((timedelta(minutes=5), 30),)

TOKEN_PATTERN = re.compile(r"^[A-Za-z0-9_-]{43}$")  # token_urlsafe(32)


def normalize_email(value):
    """Lowercased address, or None if it isn't valid."""
    if not isinstance(value, str):
        return None
    email = value.strip().lower()
    if not email or len(email) > 254:
        return None
    try:
        validate_email(email)
    except ValidationError:
        return None
    return email


def is_allowed(email):
    return email.rpartition("@")[2] in ALLOWED_DOMAINS


def client_ip(request):
    # With N trusted proxies the client is the Nth X-Forwarded-For entry from
    # the right; anything further left can be forged.
    remote = request.META.get("REMOTE_ADDR", "")
    hops = settings.TRUSTED_PROXY_COUNT
    if hops <= 0:
        return remote
    forwarded = [part.strip() for part in request.META.get("HTTP_X_FORWARDED_FOR", "").split(",") if part.strip()]
    if len(forwarded) < hops:
        return remote
    return forwarded[-hops]


def hash_token(token):
    return hashlib.sha256(token.encode("ascii")).hexdigest()


def _digest(kind, value):
    return salted_hmac("accounts.link-request." + kind, value, algorithm="sha256").hexdigest()


def allow_link_request(email, ip):
    """Check the rate limits and record the request. False if limited.

    Runs before the allowlist check so approved and unapproved addresses
    get the same responses (no account enumeration).
    """
    now = timezone.now()
    email_digest, ip_digest = _digest("email", email), _digest("ip", ip)
    with transaction.atomic():
        LinkRequest.objects.filter(created_at__lte=now - RECORD_RETENTION).delete()
        LoginToken.objects.filter(created_at__lte=now - RECORD_RETENTION).delete()
        for window, limit in EMAIL_LIMITS:
            if LinkRequest.objects.filter(email_digest=email_digest, created_at__gt=now - window).count() >= limit:
                logger.warning("Sign-in link request rate-limited (email %s)", email_digest[:12])
                return False
        for window, limit in IP_LIMITS:
            if LinkRequest.objects.filter(ip_digest=ip_digest, created_at__gt=now - window).count() >= limit:
                logger.warning("Sign-in link request rate-limited (ip %s)", ip_digest[:12])
                return False
        LinkRequest.objects.create(email_digest=email_digest, ip_digest=ip_digest, created_at=now)
    return True


def issue_link(email, base_url):
    now = timezone.now()
    token = secrets.token_urlsafe(32)
    with transaction.atomic():
        # Only the newest link works.
        LoginToken.objects.filter(email=email, used_at__isnull=True).update(used_at=now)
        LoginToken.objects.create(email=email, token_hash=hash_token(token), created_at=now,
                                  expires_at=now + LINK_LIFETIME)
    link = f"{base_url}/auth/verify?token={token}"
    minutes = int(LINK_LIFETIME.total_seconds() // 60)
    body = "\n".join([
        "Use this link to sign in to DSU Policy Lab:",
        "",
        link,
        "",
        f"The link works once and expires in {minutes} minutes.",
        "If you are off campus, connect to the DSU VPN before opening it.",
        "",
        "If you didn't request this, you can ignore this email.",
    ])
    try:
        mail.send_mail("Your DSU Policy Lab sign-in link", body, None, [email])
    except Exception as error:
        # Don't log the message itself, it could contain the link.
        logger.error("Sending a sign-in link failed: %s", type(error).__name__)
        return
    logger.info("Sign-in link issued")


def consume_token(token):
    """Use up a link and return the User, or None if it's invalid, used or expired."""
    if not isinstance(token, str) or not TOKEN_PATTERN.match(token):
        return None
    now = timezone.now()
    token_hash = hash_token(token)
    with transaction.atomic():
        # Single filtered UPDATE so two clicks at once can't both succeed.
        used = LoginToken.objects.filter(token_hash=token_hash, used_at__isnull=True,
                                         expires_at__gt=now).update(used_at=now)
        if used != 1:
            logger.info("Sign-in link rejected (unknown, used or expired)")
            return None
        email = LoginToken.objects.values_list("email", flat=True).get(token_hash=token_hash)
        if not is_allowed(email):  # allowlist may have changed since the link was sent
            return None
        user = User.objects.filter(email=email).first() or User.objects.create_user(email)
    if not user.is_active:
        logger.warning("Sign-in link used for inactive account %s", user.pk)
        return None
    logger.info("Account %s signed in", user.pk)
    return user
