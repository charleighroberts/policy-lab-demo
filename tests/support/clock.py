"""A clock a test can move, so expiry times are tested without waiting."""
import datetime
from contextlib import contextmanager
from unittest.mock import patch

START = datetime.datetime(2026, 1, 5, 9, 0, 0, tzinfo=datetime.timezone.utc)


class Clock:
    def __init__(self, start=START):
        self.now = start

    def advance(self, **amount):
        """Move forward, for example advance(minutes=15, seconds=1)."""
        step = datetime.timedelta(**amount)
        if step < datetime.timedelta(0):
            raise ValueError("The clock only moves forward")
        self.now += step
        return self.now


@contextmanager
def frozen_time(start=START):
    """Stop the clock at `start`. It moves only when the test calls advance().

    Inside the block, `django.utils.timezone.now()` and `time.time()` both give
    the clock's time. That covers Django's sessions, signed values, and fields
    with `auto_now` or `auto_now_add`.

    It does NOT reach code that:
    - imported the function by name (`from django.utils.timezone import now`);
      application code must call `timezone.now()` instead;
    - calls `datetime.datetime.now()` directly;
    - uses the database's own clock (SQL `NOW()` or a database default).
    """
    clock = Clock(start)
    with patch("django.utils.timezone.now", lambda: clock.now), \
            patch("time.time", lambda: clock.now.timestamp()):
        yield clock
