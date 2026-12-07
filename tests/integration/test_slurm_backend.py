"""The simulation with every agent move as a job on the stand-in SLURM scheduler."""
import tempfile
import time
from pathlib import Path

from django.test import TestCase, override_settings

from accounts.models import User
from fakeslurm import core
from simulation.agents import SlurmBackend
from simulation.models import AgentMove, Scenario

MOVE = "Within six hours I brief the president and allies, then authorize the brigade to deploy, unless talks start."


class SlurmTestCase(TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(folder.cleanup)
        self.spool = Path(folder.name)
        settings = override_settings(AGENT_BACKEND="slurm", SLURM_SPOOL=self.spool, SLURM_COMMAND="",
                                     FAKE_SLURM_GPUS=2, PREPARED_DELAY_SECONDS=0)
        settings.enable()
        self.addCleanup(settings.disable)
        self.user = User.objects.create_user("student@trojans.dsu.edu")
        self.client.force_login(self.user)
        self.scenario = Scenario.objects.get(title="Baltic exercise buildup")

    def wait_until_done(self, seconds=30):
        """Reload the scores page, as the browser does, until no job is pending."""
        deadline = time.time() + seconds
        while time.time() < deadline:
            page = self.client.get("/main/submitted")
            if b'http-equiv="refresh"' not in page.content:
                return page
            time.sleep(0.2)
        self.fail("the agents' jobs did not finish")


class SlurmSimulationTests(SlurmTestCase):
    def test_a_round_runs_as_two_jobs_and_shows_their_answers(self):
        self.client.post("/runs/start", {"scenario": self.scenario.pk, "opponents": "both"})
        moves = list(AgentMove.objects.all())
        self.assertEqual([move.backend for move in moves], ["slurm", "slurm"])
        for move in moves:
            self.assertRegex(move.job_id, r"^slurm:\d+:[0-9a-f]{32}$")
        self.client.post("/main/move", {"move": MOVE})
        page = self.wait_until_done()
        first_round = self.scenario.rounds.get(number=1)
        self.assertContains(page, first_round.hawk_move[:40])
        self.assertContains(page, first_round.dove_move[:40])
        self.assertEqual({move.score for move in AgentMove.objects.all()}, {78, 74})
        # The job wrote a log, as a SLURM job does, and the request and result files are tidied away.
        logs = list((self.spool / "logs").glob("slurm-*.out"))
        self.assertEqual(len(logs), 2)
        self.assertIn("model: stand-in", logs[0].read_text())
        self.assertEqual(list((self.spool / "results").iterdir()), [])
        self.assertEqual(list((self.spool / "requests").iterdir()), [])

    def test_pages_say_the_moves_come_through_a_stand_in_queue(self):
        self.assertContains(self.client.get("/scenarios"), "stand-in SLURM queue")

    def test_a_job_that_fails_shows_as_a_failed_move_and_the_round_can_go_on(self):
        self.client.post("/runs/start", {"scenario": self.scenario.pk, "opponents": "hawk"})
        move = AgentMove.objects.get()
        number = move.job_id.split(":")[1]
        with self.settings(SLURM_SPOOL=self.spool):
            import os
            from unittest.mock import patch
            with patch.dict(os.environ, {"FAKESLURM_HOME": str(self.spool)}):
                core.cancel([int(number)])
        self.client.post("/main/move", {"move": MOVE})
        page = self.wait_until_done()
        self.assertContains(page, "could not produce a move")
        self.assertEqual(AgentMove.objects.get().status, "failed")
        self.assertContains(page, "Next round")

    def test_sbatch_trouble_is_a_failed_move_not_a_crash(self):
        with override_settings(SLURM_COMMAND="definitely-not-a-real-command-xyz"), self.assertLogs("simulation"):
            response = self.client.post("/runs/start", {"scenario": self.scenario.pk, "opponents": "hawk"})
        self.assertEqual(response.status_code, 303)
        self.assertEqual(AgentMove.objects.get().status, "failed")


class ClusterPageTests(SlurmTestCase):
    def test_admins_see_the_queue_and_nobody_else_does(self):
        self.assertEqual(self.client.get("/cluster").status_code, 404)
        self.assertNotContains(self.client.get("/scenarios"), ">Cluster</a>")
        self.user.is_staff = True
        self.user.save()
        self.client.post("/runs/start", {"scenario": self.scenario.pk, "opponents": "both"})
        page = self.client.get("/cluster")
        self.assertContains(page, "fake-gpu01")
        self.assertContains(page, "pl-hawk")
        self.assertContains(page, "JobID")
        self.assertContains(self.client.get("/scenarios"), ">Cluster</a>")

    @override_settings(AGENT_BACKEND="prepared")
    def test_there_is_no_cluster_page_without_the_slurm_back_end(self):
        self.user.is_staff = True
        self.user.save()
        self.assertEqual(self.client.get("/cluster").status_code, 404)


class StateMappingTests(SlurmTestCase):
    def test_slurm_states_map_to_the_apps_words(self):
        backend = SlurmBackend()
        cases = {"PENDING": "queued", "RUNNING": "running", "COMPLETING": "running", "FAILED": "failed",
                 "TIMEOUT": "failed", "CANCELLED by 1000": "failed", "OUT_OF_MEMORY": "failed", "": "queued"}
        for printed, expected in cases.items():
            backend.command = lambda *args, printed=printed: printed + "\n"
            self.assertEqual(backend.status("slurm:5:abc"), expected, printed)

    def test_completed_without_a_result_file_is_a_failure(self):
        backend = SlurmBackend()
        backend.command = lambda *args: "COMPLETED\n"
        self.assertEqual(backend.status("slurm:5:" + "0" * 32), "failed")
