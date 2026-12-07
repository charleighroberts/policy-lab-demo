"""Unit tests for the magic-link rules in accounts/magic_links.py."""
from unittest.mock import patch

from django.core import mail
from django.test import RequestFactory, TestCase, override_settings

from accounts import magic_links
from accounts.models import LinkRequest, LoginToken, User
from tests.support.clock import frozen_time

STUDENT = "student@trojans.dsu.edu"
OUTSIDER = "someone@example.com"
BASE_URL = "http://testserver"


def token_from_outbox(message):
    return message.body.split("?token=")[1].split()[0]


class EmailRuleTests(TestCase):
    def test_addresses_are_trimmed_and_lowercased(self):
        self.assertEqual(magic_links.normalize_email("  Student@Trojans.DSU.edu "), STUDENT)

    def test_invalid_addresses_are_rejected(self):
        for value in (None, 42, "", "   ", "no-at-sign", "a@b@dsu.edu", "a b@dsu.edu", "@dsu.edu",
                      "x" * 250 + "@dsu.edu"):
            with self.subTest(value=value):
                self.assertIsNone(magic_links.normalize_email(value))

    def test_only_exact_dsu_domains_are_allowed(self):
        self.assertTrue(magic_links.is_allowed("a@dsu.edu"))
        self.assertTrue(magic_links.is_allowed("a@trojans.dsu.edu"))
        for email in ("a@evildsu.edu", "a@dsu.edu.example.com", "a@staff.dsu.edu", "a@example.com"):
            with self.subTest(email=email):
                self.assertFalse(magic_links.is_allowed(email))


class ClientIpTests(TestCase):
    def request(self, forwarded=None):
        extra = {"REMOTE_ADDR": "10.0.0.1"}
        if forwarded is not None:
            extra["HTTP_X_FORWARDED_FOR"] = forwarded
        return RequestFactory().get("/", **extra)

    @override_settings(TRUSTED_PROXY_COUNT=0)
    def test_without_proxies_forwarded_header_is_ignored(self):
        self.assertEqual(magic_links.client_ip(self.request("203.0.113.9")), "10.0.0.1")

    @override_settings(TRUSTED_PROXY_COUNT=1)
    def test_one_proxy_uses_the_address_it_appended(self):
        # The client forged "198.51.100.1"; the proxy appended the real address.
        self.assertEqual(magic_links.client_ip(self.request("198.51.100.1, 203.0.113.9")), "203.0.113.9")

    @override_settings(TRUSTED_PROXY_COUNT=2)
    def test_two_proxies(self):
        self.assertEqual(magic_links.client_ip(self.request("198.51.100.1, 203.0.113.9, 10.0.0.5")),
                         "203.0.113.9")

    @override_settings(TRUSTED_PROXY_COUNT=1)
    def test_missing_header_falls_back_to_connection_address(self):
        self.assertEqual(magic_links.client_ip(self.request()), "10.0.0.1")


class RateLimitTests(TestCase):
    def test_one_request_per_minute_per_email(self):
        with frozen_time() as clock:
            self.assertTrue(magic_links.allow_link_request(STUDENT, "10.0.0.1"))
            clock.advance(seconds=59)
            self.assertFalse(magic_links.allow_link_request(STUDENT, "10.0.0.1"))
            clock.advance(seconds=1)
            self.assertTrue(magic_links.allow_link_request(STUDENT, "10.0.0.1"))

    def test_three_per_five_minutes_per_email(self):
        with frozen_time() as clock:
            for _ in range(3):
                self.assertTrue(magic_links.allow_link_request(STUDENT, "10.0.0.1"))
                clock.advance(seconds=61)
            self.assertFalse(magic_links.allow_link_request(STUDENT, "10.0.0.1"))
            clock.advance(minutes=2)
            self.assertTrue(magic_links.allow_link_request(STUDENT, "10.0.0.1"))

    def test_twenty_per_day_per_email(self):
        with frozen_time() as clock:
            for _ in range(20):
                self.assertTrue(magic_links.allow_link_request(STUDENT, "10.0.0.1"))
                clock.advance(minutes=6)
            self.assertFalse(magic_links.allow_link_request(STUDENT, "10.0.0.1"))
            clock.advance(hours=23)
            self.assertTrue(magic_links.allow_link_request(STUDENT, "10.0.0.1"))

    def test_thirty_per_five_minutes_per_ip(self):
        with frozen_time():
            for number in range(30):
                self.assertTrue(magic_links.allow_link_request(f"s{number}@dsu.edu", "10.0.0.1"))
            self.assertFalse(magic_links.allow_link_request("s99@dsu.edu", "10.0.0.1"))
            self.assertTrue(magic_links.allow_link_request("s99@dsu.edu", "10.0.0.2"))

    def test_records_do_not_store_addresses_and_are_removed_after_a_day(self):
        with frozen_time() as clock:
            magic_links.allow_link_request(OUTSIDER, "10.0.0.1")
            row = LinkRequest.objects.get()
            self.assertNotIn("example", row.email_digest)
            self.assertNotEqual(row.ip_digest, "10.0.0.1")
            clock.advance(days=1)
            magic_links.allow_link_request(STUDENT, "10.0.0.2")
            self.assertEqual(LinkRequest.objects.count(), 1)


class IssueLinkTests(TestCase):
    def test_link_is_emailed_and_only_its_hash_is_stored(self):
        magic_links.issue_link(STUDENT, BASE_URL)
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, [STUDENT])
        self.assertIn(BASE_URL + "/auth/verify?token=", mail.outbox[0].body)
        token = token_from_outbox(mail.outbox[0])
        self.assertEqual(len(token), 43)
        stored = LoginToken.objects.get()
        self.assertEqual(stored.token_hash, magic_links.hash_token(token))
        self.assertNotIn(token, stored.token_hash)

    def test_a_new_link_retires_older_unused_links(self):
        magic_links.issue_link(STUDENT, BASE_URL)
        magic_links.issue_link(STUDENT, BASE_URL)
        first, second = (token_from_outbox(message) for message in mail.outbox)
        self.assertIsNone(magic_links.consume_token(first))
        self.assertIsNotNone(magic_links.consume_token(second))

    def test_mail_failure_is_logged_without_the_link(self):
        with patch.object(magic_links.mail, "send_mail", side_effect=OSError("relay said no")), \
                self.assertLogs("accounts.magic_links", level="ERROR") as logs:
            magic_links.issue_link(STUDENT, BASE_URL)
        self.assertEqual(logs.output, ["ERROR:accounts.magic_links:Sending a sign-in link failed: OSError"])


class ConsumeTokenTests(TestCase):
    def issue(self, email=STUDENT):
        magic_links.issue_link(email, BASE_URL)
        return token_from_outbox(mail.outbox[-1])

    def test_link_works_once_and_creates_the_account(self):
        user = magic_links.consume_token(self.issue())
        self.assertEqual(user.email, STUDENT)
        self.assertFalse(user.has_usable_password())
        self.assertEqual(User.objects.count(), 1)

    def test_second_use_fails(self):
        token = self.issue()
        self.assertIsNotNone(magic_links.consume_token(token))
        self.assertIsNone(magic_links.consume_token(token))

    def test_existing_account_is_reused(self):
        existing = User.objects.create_user(STUDENT)
        self.assertEqual(magic_links.consume_token(self.issue()), existing)
        self.assertEqual(User.objects.count(), 1)

    def test_link_expires_after_fifteen_minutes(self):
        with frozen_time() as clock:
            token = self.issue()
            clock.advance(minutes=14, seconds=59)
            self.assertIsNotNone(magic_links.consume_token(token))
        with frozen_time() as clock:
            token = self.issue("other@dsu.edu")
            clock.advance(minutes=15)
            self.assertIsNone(magic_links.consume_token(token))

    def test_malformed_or_unknown_tokens_fail(self):
        for token in (None, "", "short", "!" * 43, "A" * 43):
            with self.subTest(token=token):
                self.assertIsNone(magic_links.consume_token(token))

    def test_inactive_account_cannot_sign_in(self):
        User.objects.create_user(STUDENT, is_active=False)
        self.assertIsNone(magic_links.consume_token(self.issue()))

    def test_address_removed_from_allowlist_cannot_sign_in(self):
        token = self.issue()
        with patch.object(magic_links, "ALLOWED_DOMAINS", frozenset({"dsu.edu"})):
            self.assertIsNone(magic_links.consume_token(token))
        self.assertFalse(User.objects.exists())
