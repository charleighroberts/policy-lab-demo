"""Tests of the test environment itself: the runner, test database and stand-ins."""
import datetime
import tempfile
import time

from django.core import mail, signing
from django.db import connection
from django.test import SimpleTestCase, TestCase
from django.utils import timezone

from tests.support.clock import START, frozen_time
from tests.support.runner import NonEmptyRunner
from tests.support.slurm import FakeSlurm


class RunnerTests(SimpleTestCase):
    def test_an_empty_suite_fails(self):
        with tempfile.TemporaryDirectory() as empty:
            with self.assertRaises(SystemExit) as caught:
                NonEmptyRunner(verbosity=0).build_suite([empty])
        self.assertIn("No tests were found", str(caught.exception))


class DatabaseTests(TestCase):
    def test_tests_have_a_database(self):
        with connection.cursor() as cursor:
            cursor.execute("CREATE TABLE probe (value INTEGER)")
            cursor.execute("INSERT INTO probe VALUES (7)")
            cursor.execute("SELECT value FROM probe")
            self.assertEqual(cursor.fetchone()[0], 7)

    def test_it_is_a_test_database(self):
        name = str(connection.settings_dict["NAME"])
        self.assertTrue("memory" in name or name.startswith("test_"), name)


class MailTests(TestCase):
    def test_mail_is_kept_in_memory(self):
        self.assertEqual(mail.outbox, [])
        mail.send_mail("Subject", "Body", "no-reply@dsu.edu", ["student@trojans.dsu.edu"])
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, ["student@trojans.dsu.edu"])

    def test_each_test_starts_with_an_empty_outbox(self):
        self.assertEqual(mail.outbox, [])


class ClockTests(SimpleTestCase):
    def test_time_stands_still_until_moved(self):
        with frozen_time() as clock:
            self.assertEqual(timezone.now(), START)
            self.assertEqual(timezone.now(), START)
            clock.advance(minutes=15, seconds=1)
            self.assertEqual(timezone.now() - START, datetime.timedelta(minutes=15, seconds=1))
            self.assertEqual(time.time(), clock.now.timestamp())

    def test_real_time_returns_afterwards(self):
        with frozen_time():
            pass
        self.assertGreater(timezone.now(), START)

    def test_signed_values_expire_on_the_clock(self):
        # Django signs sessions and password-style tokens this way.
        with frozen_time() as clock:
            token = signing.TimestampSigner().sign("value")
            clock.advance(minutes=14, seconds=59)
            self.assertEqual(signing.TimestampSigner().unsign(token, max_age=900), "value")
            clock.advance(seconds=2)
            with self.assertRaises(signing.SignatureExpired):
                signing.TimestampSigner().unsign(token, max_age=900)

    def test_the_clock_does_not_go_backwards(self):
        with frozen_time() as clock:
            with self.assertRaises(ValueError):
                clock.advance(seconds=-1)


class FakeSlurmTests(SimpleTestCase):
    def test_it_is_a_stub_until_the_slurm_service_exists(self):
        with self.assertRaises(NotImplementedError):
            FakeSlurm()
