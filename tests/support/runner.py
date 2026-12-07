from django.test.runner import DiscoverRunner


class NonEmptyRunner(DiscoverRunner):
    """Django's test runner, except that finding no tests is a failure.

    The course template requires this: a required suite that is missing or
    empty must fail instead of passing with "Ran 0 tests".
    """

    def build_suite(self, *args, **kwargs):
        suite = super().build_suite(*args, **kwargs)
        if suite.countTestCases() == 0:
            raise SystemExit("No tests were found. A required test suite must not be empty.")
        return suite
