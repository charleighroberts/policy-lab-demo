"""Settings the unit and integration suites run with.

They are the application's own settings plus what only tests need. Nothing here
is used by the running application.
"""
import os
import secrets

# The app won't start without a key; tests get a throwaway one.
os.environ.setdefault("DJANGO_SECRET_KEY", "tests-only-" + secrets.token_urlsafe(32))

from app.settings import *  # noqa: E402, F403

# The application has not chosen a database yet. Until it does, tests get a
# throwaway SQLite database in memory so a test can store and read records.
# When app/settings.py defines DATABASES, this steps aside and tests use that.
if not globals().get("DATABASES"):
    DATABASES = {"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": ":memory:"}}

# Quiet logs in test output (tests can still use assertLogs).
LOGGING["loggers"]["accounts"]["level"] = "CRITICAL"  # noqa: F405

# Django's test runner, made to fail when it finds no tests.
TEST_RUNNER = "tests.support.runner.NonEmptyRunner"
