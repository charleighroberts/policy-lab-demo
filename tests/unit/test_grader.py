"""The stand-in grader and the prepared agent back end, without the database."""
from django.test import SimpleTestCase, override_settings

from simulation import grader
from simulation.agents import PreparedBackend, SlurmBackend, get_backend

DETAILED = (
    "Within six hours I brief the president and our allies, then authorize the brigade to deploy. "
    "I hold back air strikes unless the border is crossed, to avoid the risk of escalation, and "
    "notify the press by noon tomorrow."
)


class GraderTests(SimpleTestCase):
    def test_scores_are_between_0_and_100_and_average_to_the_total(self):
        result = grader.grade(DETAILED)
        self.assertEqual(len(result.criteria), 4)
        for item in result.criteria:
            self.assertTrue(0 <= item["score"] <= 100, item)
        self.assertEqual(result.score, round(sum(item["score"] for item in result.criteria) / 4))

    def test_a_detailed_move_beats_a_vague_one(self):
        vague = "We should probably think about doing something sensible about this situation fairly soon okay."
        self.assertGreater(grader.grade(DETAILED).score, grader.grade(vague).score)

    def test_a_one_line_move_is_capped_and_told_so(self):
        result = grader.grade("Deploy immediately.")
        self.assertLessEqual(result.score, 40)
        self.assertIn("very short", result.feedback)

    def test_repeating_one_word_does_not_raise_the_score(self):
        once = grader.grade("I deploy the brigade and wait for word from the capital about what happens.  " * 2)
        many = grader.grade("I deploy deploy deploy deploy deploy the brigade and wait for word from the capital. " * 2)
        self.assertEqual(once.criteria[0]["score"], many.criteria[0]["score"])

    def test_same_move_always_gets_the_same_grade(self):
        self.assertEqual(grader.grade(DETAILED), grader.grade(DETAILED))

    def test_feedback_names_the_weakest_area(self):
        result = grader.grade("I authorize the deployment and order the brigade forward and request more units now please.")
        weakest = min(result.criteria, key=lambda item: item["score"])
        self.assertIn(weakest["name"].lower(), result.feedback.lower())


class BackendTests(SimpleTestCase):
    def test_prepared_is_the_default_back_end(self):
        self.assertIsInstance(get_backend(), PreparedBackend)

    @override_settings(AGENT_BACKEND="nonsense")
    def test_unknown_back_end_is_an_error(self):
        with self.assertRaises(ValueError):
            get_backend()

    def test_slurm_back_end_says_it_is_not_written(self):
        with self.assertRaises(NotImplementedError):
            SlurmBackend().submit(None, "hawk")

    @override_settings(PREPARED_DELAY_SECONDS=60)
    def test_prepared_job_is_running_until_its_delay_passes(self):
        backend = PreparedBackend()

        class FakeRound:
            pk = 1

        self.assertEqual(backend.status(backend.submit(FakeRound(), "hawk")), "running")
        with override_settings(PREPARED_DELAY_SECONDS=0):
            self.assertEqual(backend.status(backend.submit(FakeRound(), "hawk")), "done")
