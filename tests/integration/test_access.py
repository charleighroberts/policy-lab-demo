"""The ways in other than a magic link: guest, developer passcode, Google, site handoff."""
import time
from datetime import timedelta
from unittest.mock import patch

from django.core.cache import cache
from django.test import Client, TestCase, override_settings
from django.urls import clear_script_prefix, set_script_prefix
from django.utils import timezone

from accounts import access, handoff
from accounts.models import User

CODE = "correct-horse-battery"
SECRET = "shared-secret-for-tests"


class AccessTestCase(TestCase):
    def setUp(self):
        cache.clear()
        self.addCleanup(cache.clear)

    def signed_in_email(self, client=None):
        response = (client or self.client).get("/api/me")
        return response.json().get("email") if response.status_code == 200 else None


class SignInPageTests(AccessTestCase):
    def test_guest_button_is_shown_and_the_others_only_when_set_up(self):
        page = self.client.get("/")
        self.assertContains(page, 'id="guest-sign-in"')
        self.assertNotContains(page, 'id="google-sign-in"')
        self.assertNotContains(page, 'id="dev-sign-in"')

    @override_settings(GOOGLE_CLIENT_ID="id", GOOGLE_CLIENT_SECRET="secret", DEV_LOGIN_CODE=CODE,
                       MAGIC_LINKS_ENABLED=False)
    def test_every_way_in_can_be_shown_and_the_email_form_hidden(self):
        page = self.client.get("/")
        self.assertContains(page, 'id="google-sign-in"')
        self.assertContains(page, 'id="dev-sign-in"')
        self.assertNotContains(page, 'id="invite-form"')
        self.assertContains(page, "Try the simulation.")

    @override_settings(MAGIC_LINKS_ENABLED=False)
    def test_link_requests_are_refused_when_magic_links_are_off(self):
        response = self.client.post("/api/auth/request-link", data='{"email": "student@dsu.edu"}',
                                    content_type="application/json")
        self.assertEqual(response.status_code, 404)

    def test_old_demo_login_address_goes_to_the_sign_in_page(self):
        self.assertRedirects(self.client.get("/login/"), "/", status_code=303)


class GuestTests(AccessTestCase):
    def test_guest_gets_their_own_account_and_lands_on_the_scenarios(self):
        response = self.client.post("/auth/guest")
        self.assertRedirects(response, "/main", status_code=303, fetch_redirect_response=False)
        email = self.signed_in_email()
        self.assertTrue(email.endswith("@guest.policylab.invalid"))
        self.assertEqual(self.client.get("/api/me").json()["label"], "Guest")
        other = Client()
        other.post("/auth/guest")
        self.assertNotEqual(self.signed_in_email(other), email)

    def test_guests_are_never_admins(self):
        self.client.post("/auth/guest")
        user = User.objects.get()
        self.assertFalse(user.is_staff or user.is_superuser)
        self.assertEqual(self.client.get("/admin/").status_code, 302)  # to the admin's own login

    def test_guest_sign_in_needs_post_and_csrf(self):
        self.assertEqual(self.client.get("/auth/guest").status_code, 405)
        self.assertEqual(Client(enforce_csrf_checks=True).post("/auth/guest").status_code, 403)
        self.assertFalse(User.objects.exists())

    @override_settings(GUEST_ACCESS_ENABLED=False)
    def test_guest_access_can_be_switched_off(self):
        self.assertEqual(self.client.post("/auth/guest").status_code, 404)
        self.assertNotContains(self.client.get("/"), 'id="guest-sign-in"')

    @override_settings(GUEST_ACCOUNTS_PER_HOUR=2)
    def test_one_address_can_only_make_so_many_guests_an_hour(self):
        for _ in range(2):
            Client().post("/auth/guest")
        response = Client().post("/auth/guest")
        self.assertRedirects(response, "/?signin=busy", status_code=303, fetch_redirect_response=False)
        self.assertEqual(User.objects.count(), 2)
        self.assertContains(self.client.get("/?signin=busy"), "Too many demo sessions")

    def test_old_guest_accounts_are_deleted_when_a_new_guest_arrives(self):
        old = User.objects.create_user("guest-old@guest.policylab.invalid")
        User.objects.filter(pk=old.pk).update(date_joined=timezone.now() - timedelta(days=3))
        student = User.objects.create_user("student@trojans.dsu.edu")
        User.objects.filter(pk=student.pk).update(date_joined=timezone.now() - timedelta(days=300))
        self.client.post("/auth/guest")
        self.assertFalse(User.objects.filter(pk=old.pk).exists())
        self.assertTrue(User.objects.filter(pk=student.pk).exists())


class DeveloperTests(AccessTestCase):
    def test_page_does_not_exist_until_a_passcode_is_set(self):
        self.assertEqual(self.client.get("/auth/dev-login").status_code, 404)
        self.assertEqual(self.client.post("/auth/dev-login", {"code": ""}).status_code, 404)

    @override_settings(DEV_LOGIN_CODE=CODE)
    def test_right_passcode_signs_in_as_the_one_admin_account(self):
        self.assertContains(self.client.get("/auth/dev-login"), 'name="code"')
        response = self.client.post("/auth/dev-login", {"code": CODE, "email": "boss@dsu.edu"})
        self.assertRedirects(response, "/main", status_code=303, fetch_redirect_response=False)
        self.assertEqual(self.signed_in_email(), access.DEVELOPER_EMAIL)
        self.assertEqual(self.client.get("/api/me").json()["label"], "Developer")
        self.assertEqual(self.client.get("/admin/").status_code, 200)
        self.assertContains(self.client.get("/scenarios"), ">Admin</a>")

    @override_settings(DEV_LOGIN_CODE=CODE)
    def test_wrong_passcode_is_refused_and_never_echoed(self):
        response = self.client.post("/auth/dev-login", {"code": "wrong-guess-123"})
        self.assertEqual(response.status_code, 403)
        self.assertNotContains(response, "wrong-guess-123", status_code=403)
        self.assertNotContains(response, CODE, status_code=403)
        self.assertIsNone(self.signed_in_email())
        self.assertFalse(User.objects.exists())

    @override_settings(DEV_LOGIN_CODE=CODE)
    def test_ten_wrong_passcodes_lock_it_even_for_the_right_one(self):
        with self.assertLogs("accounts", level="WARNING"):
            for _ in range(access.MAX_WRONG_CODES):
                self.client.post("/auth/dev-login", {"code": "nope"})
        self.assertEqual(self.client.post("/auth/dev-login", {"code": CODE}).status_code, 429)
        self.assertIsNone(self.signed_in_email())

    @override_settings(DEV_LOGIN_CODE=CODE)
    def test_passcode_is_not_written_to_the_log(self):
        with self.assertLogs("accounts", level="INFO") as logs:
            self.client.post("/auth/dev-login", {"code": "nope"})
            self.client.post("/auth/dev-login", {"code": CODE})
        self.assertNotIn(CODE, "\n".join(logs.output))

    @override_settings(DEV_LOGIN_CODE=CODE)
    def test_needs_a_csrf_token(self):
        self.assertEqual(Client(enforce_csrf_checks=True).post("/auth/dev-login", {"code": CODE}).status_code, 403)


@override_settings(GOOGLE_CLIENT_ID="client-id", GOOGLE_CLIENT_SECRET="client-secret",
                   PUBLIC_BASE_URL="https://example.test")
class GoogleTests(AccessTestCase):
    def start(self):
        response = self.client.get("/login/google/")
        self.assertEqual(response.status_code, 302)
        return response["Location"], self.client.session["google_state"]

    def finish(self, state, claims):
        with patch("accounts.google.exchange_code", return_value=claims) as exchange:
            response = self.client.get("/login/google/callback/", {"code": "abc", "state": state})
        return response, exchange

    def test_start_sends_the_browser_to_google_with_our_callback_address(self):
        location, state = self.start()
        self.assertTrue(location.startswith("https://accounts.google.com/o/oauth2/v2/auth?"))
        self.assertIn("redirect_uri=https%3A%2F%2Fexample.test%2Flogin%2Fgoogle%2Fcallback%2F", location)
        self.assertIn(f"state={state}", location)
        self.assertNotIn("client-secret", location)

    def test_verified_google_account_is_signed_in(self):
        _, state = self.start()
        response, _ = self.finish(state, {"email": "Person@Gmail.com", "email_verified": True})
        self.assertRedirects(response, "/main", status_code=303, fetch_redirect_response=False)
        self.assertEqual(self.signed_in_email(), "person@gmail.com")
        self.assertFalse(User.objects.get().is_staff)

    def test_unverified_or_missing_email_is_refused(self):
        for claims in ({"email": "person@gmail.com", "email_verified": False}, {"email_verified": True}):
            _, state = self.start()
            response, _ = self.finish(state, claims)
            self.assertRedirects(response, "/?signin=failed", status_code=303, fetch_redirect_response=False)
        self.assertIsNone(self.signed_in_email())
        self.assertFalse(User.objects.exists())

    def test_wrong_or_reused_state_is_refused_without_asking_google(self):
        _, state = self.start()
        response, exchange = self.finish("not-the-state", {"email": "person@gmail.com", "email_verified": True})
        self.assertRedirects(response, "/?signin=failed", status_code=303, fetch_redirect_response=False)
        exchange.assert_not_called()
        # The state was used up by that attempt, so the real one no longer works either.
        response, exchange = self.finish(state, {"email": "person@gmail.com", "email_verified": True})
        exchange.assert_not_called()
        self.assertIsNone(self.signed_in_email())

    def test_a_failure_talking_to_google_is_handled(self):
        _, state = self.start()
        with patch("accounts.google.exchange_code", side_effect=OSError("down")), self.assertLogs("accounts"):
            response = self.client.get("/login/google/callback/", {"code": "abc", "state": state})
        self.assertRedirects(response, "/?signin=failed", status_code=303, fetch_redirect_response=False)

    def test_google_cannot_reach_the_developer_account_as_admin(self):
        _, state = self.start()
        self.finish(state, {"email": access.DEVELOPER_EMAIL, "email_verified": True})
        user = User.objects.filter(email=access.DEVELOPER_EMAIL).first()
        self.assertTrue(user is None or not user.is_staff)

    @override_settings(ADMIN_EMAILS=["owner@gmail.com"])
    def test_listed_admin_address_becomes_admin(self):
        _, state = self.start()
        self.finish(state, {"email": "owner@gmail.com", "email_verified": True})
        self.assertTrue(User.objects.get().is_superuser)

    def test_switched_off_account_stays_out(self):
        User.objects.create_user("person@gmail.com", is_active=False)
        _, state = self.start()
        response, _ = self.finish(state, {"email": "person@gmail.com", "email_verified": True})
        self.assertRedirects(response, "/?signin=failed", status_code=303, fetch_redirect_response=False)
        self.assertIsNone(self.signed_in_email())

    @override_settings(GOOGLE_CLIENT_ID="", GOOGLE_CLIENT_SECRET="")
    def test_google_routes_do_not_exist_when_not_set_up(self):
        self.assertEqual(self.client.get("/login/google/").status_code, 404)
        self.assertEqual(self.client.get("/login/google/callback/").status_code, 404)


@override_settings(SSO_SHARED_SECRET=SECRET)
class HandoffTests(AccessTestCase):
    def token(self, email="member@example.com", seconds=60, secret=SECRET):
        return handoff.sign({"email": email, "exp": int(time.time()) + seconds}, secret)

    def test_signed_token_from_the_host_site_signs_in_once(self):
        token = self.token()
        response = self.client.get("/login/site/", {"token": token})
        self.assertRedirects(response, "/main", status_code=303, fetch_redirect_response=False)
        self.assertEqual(self.signed_in_email(), "member@example.com")
        replay = Client()
        replay.get("/login/site/", {"token": token})
        self.assertIsNone(self.signed_in_email(replay))

    def test_bad_tokens_are_refused(self):
        tampered = self.token()
        body, signature = tampered.split(".")
        other_body = self.token(email="admin@example.com").split(".")[0]
        bad = [
            self.token(secret="some-other-secret"),
            self.token(seconds=-5),
            self.token(seconds=3600),  # longer-lived than the host site ever makes
            other_body + "." + signature,
            "not-a-token",
            "",
        ]
        for token in bad:
            client = Client()
            response = client.get("/login/site/", {"token": token})
            self.assertRedirects(response, "/?link=expired", status_code=303, fetch_redirect_response=False)
            self.assertIsNone(self.signed_in_email(client))
        self.assertFalse(User.objects.exists())

    @override_settings(SSO_SHARED_SECRET="")
    def test_handoff_is_off_without_a_shared_secret(self):
        self.client.get("/login/site/", {"token": handoff.sign({"email": "a@b.co", "exp": int(time.time()) + 60}, "")})
        self.assertIsNone(self.signed_in_email())


@override_settings(FORCE_SCRIPT_NAME="/AISLURMproject/app", URL_PREFIX="/AISLURMproject/app",
                   STATIC_URL="/AISLURMproject/app/assets/")
class UnderAFolderTests(AccessTestCase):
    """When the app is served inside a bigger site, every link must carry the folder."""

    def setUp(self):
        super().setUp()
        # The real server sets this from FORCE_SCRIPT_NAME on every request; Django's test client does not.
        set_script_prefix("/AISLURMproject/app/")
        self.addCleanup(clear_script_prefix)

    def test_pages_and_redirects_carry_the_folder(self):
        page = self.client.get("/")
        self.assertContains(page, 'content="/AISLURMproject/app/"')
        self.assertContains(page, 'href="/AISLURMproject/app/assets/sim.css"')
        self.assertContains(page, 'action="/AISLURMproject/app/auth/guest"')
        response = self.client.post("/auth/guest")
        self.assertEqual(response["Location"], "/AISLURMproject/app/main")
        self.assertEqual(self.client.get("/main")["Location"], "/AISLURMproject/app/scenarios")
        self.assertContains(self.client.get("/scenarios"), 'action="/AISLURMproject/app/runs/start"')
