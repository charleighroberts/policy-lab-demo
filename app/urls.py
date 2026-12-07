"""Page, sign-in API, simulation and health routes."""
import os

from django.contrib import admin
from django.urls import include, path

from accounts import views as accounts
from app.views import api_status, check_email_page, health, home


def health_route():
    return path(os.environ.get("HEALTH_PATH", "/healthz").lstrip("/"), health)


urlpatterns = [
    path("", home, name="home"),
    path("check-email", check_email_page, name="check_email"),
    # Magic links
    path("auth/verify", accounts.verify, name="verify"),
    path("api/auth/request-link", accounts.request_link, name="request_link"),
    # Other ways in
    path("auth/guest", accounts.guest_login, name="guest_login"),
    path("auth/dev-login", accounts.dev_login, name="dev_login"),
    # These three keep the earlier demo's addresses: the Google redirect address
    # is registered with Google, and the host site's launch page links to the others.
    path("login/", accounts.old_login_page),
    path("login/google/", accounts.google_start, name="google_start"),
    path("login/google/callback/", accounts.google_callback, name="google_callback"),
    path("login/site/", accounts.site_handoff, name="site_handoff"),
    # Session
    path("api/auth/logout", accounts.logout_view, name="logout"),
    path("api/me", accounts.me, name="me"),
    path("api/session/ping", accounts.session_ping, name="session_ping"),
    path("api/status/", api_status),
    path("api/status", api_status, name="status"),
    path("admin/", admin.site.urls),
    path("", include("simulation.urls")),
    health_route(),
]
