"""Checks on application settings and migrations."""
import os
import subprocess
import sys
from io import StringIO

from django.conf import settings
from django.core.management import call_command
from django.test import SimpleTestCase, TestCase


class SecretKeyTests(SimpleTestCase):
    def import_settings(self, **env):
        clean = {name: value for name, value in os.environ.items()
                 if name not in ("DJANGO_SECRET_KEY", "DJANGO_DEBUG", "DJANGO_SETTINGS_MODULE")}
        return subprocess.run([sys.executable, "-c", "import app.settings"], cwd=settings.BASE_DIR,
                              env={**clean, **env}, capture_output=True, text=True, timeout=60)

    def test_missing_key_outside_debug_stops_startup(self):
        result = self.import_settings()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("DJANGO_SECRET_KEY is not set", result.stderr)

    def test_missing_key_in_debug_starts_with_a_warning(self):
        result = self.import_settings(DJANGO_DEBUG="1", PYTHONWARNINGS="always")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("DJANGO_SECRET_KEY is not set", result.stderr)

    def test_key_from_environment_is_used(self):
        self.assertEqual(self.import_settings(DJANGO_SECRET_KEY="x" * 50).returncode, 0)


class MigrationTests(TestCase):
    def test_models_and_migrations_match(self):
        # Fails if a model changed without a matching migration.
        call_command("makemigrations", "--check", "--dry-run", stdout=StringIO())
