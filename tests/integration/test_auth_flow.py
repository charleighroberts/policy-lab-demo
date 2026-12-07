"""The magic-link sign-in flow through Django's URLs, views, middleware and database."""
import json
import re

from django.conf import settings
from django.contrib.sessions.models import Session
from django.core import mail
from django.test import Client, TestCase, override_settings

from accounts.models import LoginToken, User
from tests.support.clock import frozen_time

STUDENT = "student@trojans.dsu.edu"
OUTSIDER = "someone@example.com"
SESSION_COOKIE = settings.SESSION_COOKIE_NAME


class FlowTestCase(TestCase):
    def request_link(self, email, client=None):
        return (client or self.client).post("/api/auth/request-link", data=json.dumps({"email": email}),
                                            content_type="application/json")

    def latest_token(self):
        return mail.outbox[-1].body.split("?token=")[1].split()[0]

    def sign_in(self, email=STUDENT, client=None):
        client = client or self.client
        self.assertEqual(self.request_link(email, client).status_code, 204)
        return client.post("/auth/verify", {"token": self.latest_token()})


class SignInTests(FlowTestCase):
    def test_valid_link_signs_in(self):
        self.assertEqual(self.request_link(STUDENT).status_code, 204)
        self.assertEqual(len(mail.outbox), 1)
        token = self.latest_token()
        self.assertFalse(LoginToken.objects.filter(token_hash__contains=token).exists())

        page = self.client.get("/auth/verify", {"token": token})
        self.assertEqual(page.status_code, 200)
        self.assertContains(page, "Continue to Policy Lab")
        self.assertContains(page, f'value="{token}"')

        response = self.client.post("/auth/verify", {"token": token})
        self.assertEqual(response.status_code, 303)
        self.assertEqual(response["Location"], "/main")
        self.assertEqual(self.client.get("/api/me").json(), {"email": STUDENT, "label": STUDENT})
        self.assertContains(self.client.get("/main", follow=True), "Choose a scenario")
        self.assertEqual(User.objects.get().email, STUDENT)

    def test_link_cannot_be_used_twice(self):
        self.sign_in()
        token = self.latest_token()
        other = Client()
        response = other.post("/auth/verify", {"token": token})
        self.assertEqual(response.status_code, 303)
        self.assertEqual(response["Location"], "/?link=expired")
        self.assertEqual(other.get("/api/me").status_code, 401)

    def test_expired_link_fails(self):
        with frozen_time() as clock:
            self.request_link(STUDENT)
            clock.advance(minutes=15, seconds=1)
            response = self.client.post("/auth/verify", {"token": self.latest_token()})
            self.assertEqual(response["Location"], "/?link=expired")
            self.assertEqual(self.client.get("/api/me").status_code, 401)

    def test_opening_the_link_does_not_use_it(self):
        self.request_link(STUDENT)
        token = self.latest_token()
        for _ in range(3):  # a mail scanner, then the student, then a reload
            self.assertEqual(self.client.get("/auth/verify", {"token": token}).status_code, 200)
        self.assertIsNone(LoginToken.objects.get().used_at)
        self.assertEqual(self.client.post("/auth/verify", {"token": token})["Location"], "/main")

    def test_malformed_link_goes_back_to_the_invite_page(self):
        for query in ({}, {"token": "short"}, {"token": "<script>" * 6}):
            response = self.client.get("/auth/verify", query)
            self.assertEqual(response.status_code, 303)
            self.assertEqual(response["Location"], "/?link=expired")

    @override_settings(PUBLIC_BASE_URL="https://policylab.example.edu")
    def test_links_use_the_public_address_when_set(self):
        self.request_link(STUDENT)
        self.assertIn("https://policylab.example.edu/auth/verify?token=", mail.outbox[0].body)


class NoEnumerationTests(FlowTestCase):
    def assertSameResponse(self, first, second):
        self.assertEqual(first.status_code, second.status_code)
        self.assertEqual(first.content, second.content)
        self.assertEqual(dict(first.headers), dict(second.headers))
        self.assertEqual(sorted(first.cookies), sorted(second.cookies))

    def test_non_dsu_address_gets_the_identical_response_and_no_email(self):
        with frozen_time():  # responses carry a timestamp (Expires); keep it equal
            outsider = self.request_link(OUTSIDER, Client())
            self.assertEqual(mail.outbox, [])
            student = self.request_link(STUDENT, Client())
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(outsider.status_code, 204)
        self.assertSameResponse(outsider, student)

    def test_new_and_existing_accounts_get_the_identical_response(self):
        User.objects.create_user(STUDENT)
        with frozen_time():
            existing = self.request_link(STUDENT, Client())
            new = self.request_link("new.student@dsu.edu", Client())
        self.assertSameResponse(existing, new)

    def test_rate_limits_apply_identically_to_non_dsu_addresses(self):
        with frozen_time():
            for email in (STUDENT, OUTSIDER):
                self.assertEqual(self.request_link(email).status_code, 204)
            student, outsider = self.request_link(STUDENT), self.request_link(OUTSIDER)
        self.assertEqual(student.status_code, 429)
        self.assertEqual(student.json(), {"error": "rate_limited"})
        self.assertSameResponse(student, outsider)
        self.assertEqual(len(mail.outbox), 1)


class RequestValidationTests(FlowTestCase):
    def test_rate_limits_trigger(self):
        with frozen_time() as clock:
            self.assertEqual(self.request_link(STUDENT).status_code, 204)
            self.assertEqual(self.request_link(STUDENT).status_code, 429)  # 1 per 60 s
            for _ in range(2):
                clock.advance(seconds=61)
                self.assertEqual(self.request_link(STUDENT).status_code, 204)
            clock.advance(seconds=61)
            self.assertEqual(self.request_link(STUDENT).status_code, 429)  # 3 per 5 minutes

    def test_per_ip_limit_triggers(self):
        # 30 different addresses (approved or not) from one IP, then the 31st is refused.
        with frozen_time():
            for number in range(30):
                domain = "dsu.edu" if number % 2 else "example.com"
                self.assertEqual(self.request_link(f"s{number}@{domain}").status_code, 204)
            self.assertEqual(self.request_link("s30@dsu.edu").status_code, 429)

    def test_bad_requests_are_rejected(self):
        for body in ("not json", json.dumps(["list"]), json.dumps({}), json.dumps({"email": "nope"}),
                     json.dumps({"email": "a" * 3000 + "@dsu.edu"})):
            with self.subTest(body=body[:30]):
                response = self.client.post("/api/auth/request-link", data=body, content_type="application/json")
                self.assertEqual(response.status_code, 400)
        self.assertEqual(mail.outbox, [])

    def test_endpoints_reject_wrong_methods(self):
        for path in ("/api/auth/request-link", "/api/auth/logout", "/api/session/ping"):
            self.assertEqual(self.client.get(path).status_code, 405)
        self.assertEqual(self.client.post("/api/me").status_code, 405)
        self.assertEqual(self.client.post("/main").status_code, 405)


class SessionTests(FlowTestCase):
    def test_me_and_main_require_sign_in(self):
        response = self.client.get("/api/me")
        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.json(), {"error": "not_authenticated"})
        self.assertIn("no-store", response["Cache-Control"])
        main = self.client.get("/main")
        self.assertEqual(main.status_code, 303)
        self.assertEqual(main["Location"], "/")

    def test_logout_ends_the_session_on_the_server(self):
        self.sign_in()
        old_cookie = self.client.cookies[SESSION_COOKIE].value
        self.assertTrue(Session.objects.filter(session_key=old_cookie).exists())

        self.assertEqual(self.client.post("/api/auth/logout").status_code, 204)
        self.assertFalse(Session.objects.filter(session_key=old_cookie).exists())
        self.assertEqual(self.client.get("/api/me").status_code, 401)

        replay = Client()
        replay.cookies[SESSION_COOKIE] = old_cookie
        self.assertEqual(replay.get("/api/me").json(), {"error": "session_expired"})
        self.assertEqual(replay.get("/main").status_code, 303)

    def test_logout_without_a_session_is_harmless(self):
        self.assertEqual(self.client.post("/api/auth/logout").status_code, 204)

    def test_idle_session_expires_and_reading_does_not_extend_it(self):
        with frozen_time() as clock:
            self.sign_in()
            clock.advance(minutes=14)
            self.assertEqual(self.client.get("/api/me").status_code, 200)
            clock.advance(minutes=1, seconds=1)
            response = self.client.get("/api/me")
            self.assertEqual(response.status_code, 401)
            self.assertEqual(response.json(), {"error": "session_expired"})

    def test_ping_and_opening_the_page_count_as_activity(self):
        with frozen_time() as clock:
            self.sign_in()
            clock.advance(minutes=10)
            self.assertEqual(self.client.post("/api/session/ping").status_code, 204)
            clock.advance(minutes=14)
            self.assertEqual(self.client.get("/scenarios").status_code, 200)
            clock.advance(minutes=14, seconds=59)
            self.assertEqual(self.client.get("/api/me").status_code, 200)
            clock.advance(seconds=2)
            self.assertEqual(self.client.get("/api/me").status_code, 401)
            self.assertEqual(self.client.post("/api/session/ping").status_code, 401)

    def test_session_cookie_flags(self):
        response = self.sign_in()
        cookie = response.cookies[SESSION_COOKIE]
        self.assertTrue(cookie["httponly"])
        self.assertEqual(cookie["samesite"], "Lax")
        self.assertTrue(cookie["secure"])  # tests run with DEBUG off, like production
        self.assertEqual(cookie["max-age"], 900)

    def test_signing_in_issues_a_new_session_id(self):
        self.client.get("/")
        self.client.cookies[SESSION_COOKIE] = "attacker-chosen-session-id"
        self.sign_in()
        self.assertNotEqual(self.client.cookies[SESSION_COOKIE].value, "attacker-chosen-session-id")


class CsrfTests(FlowTestCase):
    def setUp(self):
        self.client = Client(enforce_csrf_checks=True)

    def csrf_header(self):
        return {"HTTP_X_CSRFTOKEN": self.client.cookies["csrftoken"].value}

    def test_fresh_page_load_gives_the_browser_a_readable_csrf_cookie(self):
        for path in ("/", "/check-email"):
            with self.subTest(path=path):
                cookie = Client().get(path).cookies["csrftoken"]
                self.assertTrue(cookie.value)
                self.assertFalse(cookie["httponly"])  # assets/api.js must be able to read it
                self.assertEqual(cookie["samesite"], "Lax")

    def test_post_endpoints_refuse_requests_without_a_token(self):
        self.client.get("/")  # has the cookie, but sends no header or form field
        self.assertEqual(self.client.post("/api/auth/request-link", data=json.dumps({"email": STUDENT}),
                                          content_type="application/json").status_code, 403)
        self.assertEqual(mail.outbox, [])
        for path in ("/api/auth/logout", "/api/session/ping", "/auth/verify"):
            with self.subTest(path=path):
                self.assertEqual(self.client.post(path).status_code, 403)

    def test_whole_flow_works_with_csrf_tokens(self):
        self.client.get("/")
        response = self.client.post("/api/auth/request-link", data=json.dumps({"email": STUDENT}),
                                    content_type="application/json", **self.csrf_header())
        self.assertEqual(response.status_code, 204)

        page = self.client.get("/auth/verify", {"token": self.latest_token()})
        form_token = re.search(r'name="csrfmiddlewaretoken" value="([^"]+)"', page.content.decode()).group(1)
        response = self.client.post("/auth/verify", {"token": self.latest_token(),
                                                     "csrfmiddlewaretoken": form_token})
        self.assertEqual(response["Location"], "/main")

        # Signing in rotates the CSRF token; the browser picks up the new cookie.
        self.assertEqual(self.client.post("/api/session/ping", **self.csrf_header()).status_code, 204)
        self.assertEqual(self.client.post("/api/auth/logout", **self.csrf_header()).status_code, 204)
        self.assertEqual(self.client.get("/api/me").status_code, 401)


class PageTests(FlowTestCase):
    def test_invite_form_is_wired_to_the_api(self):
        page = self.client.get("/")
        self.assertContains(page, 'id="invite-form"')
        self.assertContains(page, 'id="email-hint"')
        self.assertContains(page, 'src="/assets/index.js"')

    def test_check_email_page_takes_the_address_from_the_script_not_the_url(self):
        page = self.client.get("/check-email", {"email": "leak@dsu.edu"})
        self.assertEqual(page.status_code, 200)
        self.assertContains(page, 'src="/assets/check-email.js"')
        self.assertNotContains(page, "leak@dsu.edu")
        self.assertNotContains(page, "alex.student")

    def test_main_page_is_wired_to_the_api(self):
        self.sign_in()
        # With no simulation started yet, /main sends the student to pick a scenario.
        self.assertRedirects(self.client.get("/main"), "/scenarios", status_code=303)
        page = self.client.get("/scenarios")
        self.assertContains(page, 'src="/assets/main.js"')
        self.assertContains(page, "data-sign-out-api")
        self.assertContains(page, "data-signed-in-email")
        self.assertContains(page, 'name="csrf-token"')
        self.assertNotContains(page, "[API call #")
        self.assertIn("csrftoken", page.cookies)
