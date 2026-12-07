"""Django settings. Environment variables are listed in .env.example."""
import os
import secrets
import warnings
from pathlib import Path

from django.core.exceptions import ImproperlyConfigured

BASE_DIR = Path(__file__).resolve().parent.parent

DEBUG = os.environ.get("DJANGO_DEBUG") == "1"

# Must be the same for every server process or sessions break.
SECRET_KEY = os.environ.get("DJANGO_SECRET_KEY", "")
if not SECRET_KEY:
    if not DEBUG:
        raise ImproperlyConfigured(
            "DJANGO_SECRET_KEY is not set. Set a long random value in .env. "
            "For local development, set DJANGO_DEBUG=1 or set your own key."
        )
    warnings.warn("DJANGO_SECRET_KEY is not set; using a random key, so sessions end on restart.")
    SECRET_KEY = secrets.token_urlsafe(48)


def env_list(name, default=""):
    return [item.strip() for item in os.environ.get(name, default).split(",") if item.strip()]


ALLOWED_HOSTS = env_list("DJANGO_ALLOWED_HOSTS", "127.0.0.1,localhost,testserver")

# Public https:// address of the site, without the URL prefix. Used in sign-in
# links, in the Google redirect address, and trusted for CSRF behind the proxy.
PUBLIC_BASE_URL = os.environ.get("DJANGO_PUBLIC_BASE_URL", "").rstrip("/")
CSRF_TRUSTED_ORIGINS = [PUBLIC_BASE_URL] if PUBLIC_BASE_URL else []

# Reverse proxies in front of the app (for the per-IP rate limits).
TRUSTED_PROXY_COUNT = int(os.environ.get("DJANGO_TRUSTED_PROXY_COUNT") or "0")
if TRUSTED_PROXY_COUNT:
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")

# When the app is served under a folder of a bigger site (for example
# /AISLURMproject/app), the proxy strips that folder before the request gets
# here. Django still has to put it back on every link it writes.
URL_PREFIX = os.environ.get("DJANGO_URL_PREFIX", "").rstrip("/")
if URL_PREFIX:
    FORCE_SCRIPT_NAME = URL_PREFIX
    SESSION_COOKIE_PATH = CSRF_COOKIE_PATH = URL_PREFIX + "/"
    # Own cookie names, so they can't collide with the site the app sits inside.
    SESSION_COOKIE_NAME = "policylab_session"
    CSRF_COOKIE_NAME = "policylab_csrftoken"

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.contenttypes",
    "django.contrib.auth",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "accounts",
    "simulation",
]
MIDDLEWARE = [
    "app.middleware.ValidateHostMiddleware",
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
]
ROOT_URLCONF = "app.urls"
TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "pages"],
        "APP_DIRS": True,  # the admin site's own templates
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "simulation.views.build_info",
            ],
        },
    }
]
WSGI_APPLICATION = "app.wsgi.application"

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": os.environ.get("DJANGO_SQLITE_PATH") or BASE_DIR / "db.sqlite3",
    }
}
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
# Can't change after the first migration.
AUTH_USER_MODEL = "accounts.User"
USE_TZ = True
TIME_ZONE = "UTC"

# 15-minute idle timeout. Only "activity" views extend it, not every request.
SESSION_COOKIE_AGE = 15 * 60
SESSION_SAVE_EVERY_REQUEST = False
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Lax"
SESSION_COOKIE_SECURE = not DEBUG

# The pages send the token from a <meta> tag as the X-CSRFToken header.
CSRF_COOKIE_HTTPONLY = False
CSRF_COOKIE_SAMESITE = "Lax"
CSRF_COOKIE_SECURE = not DEBUG

# ---------- Ways to sign in ----------
# Each one is off until its setting is filled in, except guest access.

# Magic links by email (the team's original sign-in). Needs a mail server.
MAGIC_LINKS_ENABLED = os.environ.get("DJANGO_MAGIC_LINKS", "1") == "1"

# "Try the demo": every visitor gets a throwaway guest account. No passcode.
GUEST_ACCESS_ENABLED = os.environ.get("DJANGO_GUEST_ACCESS", "1") == "1"
GUEST_ACCOUNTS_PER_HOUR = int(os.environ.get("DJANGO_GUEST_ACCOUNTS_PER_HOUR") or "30")
GUEST_ACCOUNT_DAYS = 2  # guest accounts older than this are deleted

# Google sign-in. Register PUBLIC_BASE_URL + URL_PREFIX + /login/google/callback/ with Google.
GOOGLE_CLIENT_ID = os.environ.get("GOOGLE_CLIENT_ID", "")
GOOGLE_CLIENT_SECRET = os.environ.get("GOOGLE_CLIENT_SECRET", "")

# Sign-in handed over by the site this app sits inside (see accounts/handoff.py).
SSO_SHARED_SECRET = os.environ.get("SSO_SHARED_SECRET", "")

# Developer sign-in: a passcode that opens one fixed admin account.
DEV_LOGIN_CODE = os.environ.get("DJANGO_DEV_LOGIN_CODE", "").strip()
if DEV_LOGIN_CODE and len(DEV_LOGIN_CODE) < 12:
    raise ImproperlyConfigured("DJANGO_DEV_LOGIN_CODE must be at least 12 characters, or left empty.")

# These addresses become admins when they sign in with Google or by handoff.
ADMIN_EMAILS = [email.lower() for email in env_list("DJANGO_ADMIN_EMAILS")]

# ---------- The AI agents ----------
# "prepared": the app looks up the answer written for the round. No jobs.
# "slurm":    each move is a job submitted with sbatch and watched with sacct.
AGENT_BACKEND = os.environ.get("AGENT_BACKEND", "prepared")
# How long a prepared answer pretends to take, so the "still thinking" state is real.
PREPARED_DELAY_SECONDS = float(os.environ.get("PREPARED_DELAY_SECONDS") or "3")
# Empty: use the stand-in scheduler in fakeslurm/, which runs jobs on this computer.
# For a real cluster, the command to put in front of sbatch/sacct, e.g. "ssh me@cluster".
SLURM_COMMAND = os.environ.get("SLURM_COMMAND", "")
# Where requests, results and job logs go. The stand-in keeps its queue here too.
SLURM_SPOOL = os.environ.get("SLURM_SPOOL") or BASE_DIR / "slurm-spool"
# How many jobs the stand-in runs at once. The rest wait in the queue.
FAKE_SLURM_GPUS = int(os.environ.get("FAKE_SLURM_GPUS") or "2")

# Prints emails to the terminal locally.
EMAIL_HOST = os.environ.get("DJANGO_EMAIL_HOST", "")
if DEBUG and not EMAIL_HOST:
    EMAIL_BACKEND = "django.core.mail.backends.console.EmailBackend"
else:
    EMAIL_BACKEND = "django.core.mail.backends.smtp.EmailBackend"
EMAIL_PORT = int(os.environ.get("DJANGO_EMAIL_PORT") or "587")
EMAIL_HOST_USER = os.environ.get("DJANGO_EMAIL_HOST_USER", "")
EMAIL_HOST_PASSWORD = os.environ.get("DJANGO_EMAIL_HOST_PASSWORD", "")
EMAIL_USE_TLS = (os.environ.get("DJANGO_EMAIL_USE_TLS") or "1") == "1"
EMAIL_TIMEOUT = 10
DEFAULT_FROM_EMAIL = os.environ.get("DJANGO_DEFAULT_FROM_EMAIL") or "webmaster@localhost"

# Sign-in events (no emails or tokens).
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "handlers": {"console": {"class": "logging.StreamHandler"}},
    "loggers": {
        "accounts": {"handlers": ["console"], "level": "INFO"},
        "simulation": {"handlers": ["console"], "level": "INFO"},
    },
}

STATIC_URL = URL_PREFIX + "/assets/"
# The proxy has already stripped URL_PREFIX when WhiteNoise sees the request.
WHITENOISE_STATIC_PREFIX = "/assets/"
STATICFILES_DIRS = [BASE_DIR / "pages" / "assets"]
STATIC_ROOT = BASE_DIR / "staticfiles"
