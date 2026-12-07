"""The stand-in SLURM scheduler, through its commands. Jobs here are real, short processes."""
import io
import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from fakeslurm import core
from fakeslurm.cli import main

JOB = """#!/usr/bin/env python3
#SBATCH --job-name=fromscript
#SBATCH --gres=gpu:1
#SBATCH --time=00:01:00
import os, sys, time
print("job", os.environ["SLURM_JOB_ID"], "gpu", os.environ["CUDA_VISIBLE_DEVICES"], "args", sys.argv[1:])
time.sleep(float(sys.argv[1]) if len(sys.argv) > 1 else 0)
sys.exit(int(sys.argv[2]) if len(sys.argv) > 2 else 0)
"""


class FakeSlurmTestCase(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(folder.cleanup)
        self.home = Path(folder.name)
        environment = patch.dict(os.environ, {"FAKESLURM_HOME": str(self.home), "FAKESLURM_GPUS": "2"})
        environment.start()
        self.addCleanup(environment.stop)
        self.addCleanup(self.cancel_everything)
        self.script = self.home / "job.py"
        self.script.write_text(JOB, encoding="utf-8")

    def cancel_everything(self):
        core.cancel([job["id"] for job in core.jobs(states=core.ACTIVE)])

    def run_command(self, *argv):
        out = io.StringIO()
        main([str(arg) for arg in argv], out)
        return out.getvalue()

    def sbatch(self, *args):
        return int(self.run_command("sbatch", "--parsable", "-D", self.home, self.script, *args))

    def state(self, job_id):
        return self.run_command("sacct", "-X", "-n", "-P", "-j", job_id, "--format=State").strip()

    def wait_for(self, job_id, *states, seconds=20):
        deadline = time.time() + seconds
        while time.time() < deadline:
            if self.state(job_id) in states:
                return self.state(job_id)
            time.sleep(0.1)
        self.fail(f"job {job_id} is {self.state(job_id)}, wanted {states}")


class SubmitTests(FakeSlurmTestCase):
    def test_sbatch_prints_what_slurm_prints_and_numbers_go_up(self):
        first = self.run_command("sbatch", "-D", self.home, self.script)
        self.assertRegex(first, r"^Submitted batch job \d+\n$")
        number = int(first.split()[-1])
        self.assertEqual(self.sbatch(), number + 1)
        self.assertGreaterEqual(number, core.FIRST_JOB_ID)

    def test_job_runs_and_writes_its_output_file(self):
        job_id = self.sbatch(0)
        self.assertEqual(self.wait_for(job_id, "COMPLETED", "FAILED"), "COMPLETED")
        output = (self.home / f"slurm-{job_id}.out").read_text()
        self.assertIn(f"job {job_id} gpu 0 args ['0']", output)

    def test_options_come_from_the_script_and_the_command_line_wins(self):
        self.sbatch(0)
        self.assertIn("fromscript", self.run_command("sacct", "-n", "--format=JobName"))
        self.run_command("sbatch", "-D", self.home, "--job-name=byhand", "--output=named-%j.log", self.script, 0)
        names = self.run_command("sacct", "-n", "-P", "--format=JobID,JobName")
        job_id = [line.split("|")[0] for line in names.splitlines() if line.endswith("byhand")][0]
        self.wait_for(job_id, "COMPLETED")
        self.assertTrue((self.home / f"named-{job_id}.log").exists())

    def test_failing_job_is_failed_with_its_exit_code(self):
        job_id = self.sbatch(0, 3)
        self.assertEqual(self.wait_for(job_id, "COMPLETED", "FAILED"), "FAILED")
        self.assertIn("3:0", self.run_command("sacct", "-n", "-j", job_id, "--format=ExitCode"))

    def test_missing_script_and_impossible_request_are_refused(self):
        with self.assertRaises(SystemExit):
            self.run_command("sbatch", self.home / "nope.py")
        with self.assertRaises(SystemExit):
            self.run_command("sbatch", "--gres=gpu:9", self.script)
        self.assertEqual(self.run_command("sacct", "-n"), "")


class QueueTests(FakeSlurmTestCase):
    def test_only_as_many_jobs_run_as_there_are_gpus_and_the_rest_wait_their_turn(self):
        first, second, third = self.sbatch(2), self.sbatch(2), self.sbatch(0)
        self.assertEqual([self.state(job) for job in (first, second, third)], ["RUNNING", "RUNNING", "PENDING"])
        queue = self.run_command("squeue")
        self.assertIn("NODELIST(REASON)", queue)
        self.assertIn("(Resources)", queue)
        self.assertIn(" alloc ", self.run_command("sinfo"))
        # Nobody has to ask: the waiting job starts when a GPU comes free.
        self.wait_for(first, "COMPLETED")
        self.wait_for(third, "RUNNING", "COMPLETED")
        self.wait_for(third, "COMPLETED")
        self.assertEqual(self.run_command("squeue", "-h"), "")
        self.assertIn(" idle ", self.run_command("sinfo"))

    def test_scancel_stops_a_running_job_and_removes_a_waiting_one(self):
        running, other, waiting = self.sbatch(30), self.sbatch(30), self.sbatch(30)
        self.run_command("scancel", waiting)
        self.assertEqual(self.state(waiting), "CANCELLED")
        self.run_command("scancel", f"{running},{other}")
        self.assertEqual(self.state(running), "CANCELLED")
        self.assertEqual(self.run_command("squeue", "-h"), "")

    def test_job_over_its_time_limit_is_stopped(self):
        job_id = int(self.run_command("sbatch", "--parsable", "-D", self.home, "--time=0:01", self.script, 30))
        self.assertEqual(self.wait_for(job_id, "TIMEOUT", "COMPLETED", "FAILED"), "TIMEOUT")
        self.assertIn("TIME LIMIT", (self.home / f"slurm-{job_id}.out").read_text())


class FormatTests(unittest.TestCase):
    def test_time_limits(self):
        for text, seconds in (("5", 300), ("0:30", 30), ("01:00:00", 3600), ("1-00:00:00", 86400), ("2-12", 216000)):
            self.assertEqual(core.parse_time(text), seconds, text)

    def test_gres(self):
        for text, gpus in (("gpu", 1), ("gpu:2", 2), ("gpu:a100:4", 4), ("mps:50", 0)):
            self.assertEqual(core.parse_gres(text), gpus, text)

    def test_unknown_sacct_field_is_an_error(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder, \
                patch.dict(os.environ, {"FAKESLURM_HOME": folder}), self.assertRaises(SystemExit):
            main(["sacct", "--format=Nonsense"], io.StringIO())
