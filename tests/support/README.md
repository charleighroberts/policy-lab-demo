# Test environment

This folder holds what the unit and integration tests
need in order to run without DSU's mail server or GPU cluster.

## Running the tests

```sh
python manage.py test tests --settings tests.settings         # everything
python manage.py test tests/unit --settings tests.settings    # one suite
python manage.py test tests/unit --settings tests.settings -k clock   # tests whose name contains "clock"
```

The unit and integration suites run with Django's test runner. It builds an
empty test database before the tests and throws it away afterwards, and it puts
each `django.test.TestCase` test in a transaction that is undone at the end, so
tests cannot affect each other through the database.

`tests/settings.py` is the application's settings plus what only tests need.

## Writing a test

- Put it in `tests/unit` (one piece of code) or `tests/integration` (a real
  HTTP request, or several parts together).
- Use `django.test.TestCase`. Use `SimpleTestCase` if the test never touches
  the database.
- If the test comes from a case in `tests/requirements-tests/`, put the case ID
  in the test's name, for example `test_tc_u04_05_empty_response_is_rejected`,
  and change the `Status` line in the case file.
- An empty suite fails. That is on purpose.

## Stand-ins

| For | Use | Notes |
| --- | --- | --- |
| Email | `django.core.mail.outbox` | Django's test runner switches to in-memory mail by itself. Every test starts with an empty outbox. The app must send mail only through `django.core.mail`. |
| Time | `tests.support.clock.frozen_time` | Stops the clock; the test moves it with `advance()`. |
| The GPU cluster | Not written yet | `tests/support/slurm.py` is a stub. See below. |

### Email

```python
from django.core import mail

mail.send_mail("Subject", "Body", "no-reply@dsu.edu", ["student@trojans.dsu.edu"])
assert len(mail.outbox) == 1
assert mail.outbox[0].to == ["student@trojans.dsu.edu"]
```

### Time

```python
from django.utils import timezone
from tests.support.clock import frozen_time

with frozen_time() as clock:
    started = timezone.now()
    clock.advance(minutes=15, seconds=1)
    assert timezone.now() - started > datetime.timedelta(minutes=15)
```

For this to work, application code must get the time from
`django.utils.timezone.now()`, called as `timezone.now()`. The clock does not
reach `from django.utils.timezone import now`, `datetime.datetime.now()`, or the
database's own clock.

### The GPU cluster (stub)

`tests/support/slurm.py` is a stub. The application has no SLURM code yet, and
the team has not decided how the SLURM service will reach the cluster, so there
is nothing for a fake to copy. `FakeSlurm` raises `NotImplementedError` if used.

When the real SLURM service is added, replace the stub with a fake that has the
same methods and lets a test choose the answers.

## Not here yet

- **A stand-in for the GPU cluster.** See the stub above. Tests that need
  agent or grader output cannot be written until it exists.
- **A database chosen by the application.** Tests use a throwaway SQLite
  database until `app/settings.py` defines one.
- **A PostgreSQL job in CI.** Cases about two requests arriving at the same
  moment only mean something on PostgreSQL.
- **A browser test tool.** Cases labelled `agent` are run by hand or by a
  coding agent driving a browser.
