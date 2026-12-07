"""Where the agents' moves come from.

The rest of the app only uses the three methods on AgentBackend. A move is a
job: submit() starts it and returns a job id, status() says how far along it
is, result() returns the finished move. That is how a GPU cluster works too,
so a real back end can replace the prepared one without touching any page.
"""
import json
import os
import shlex
import subprocess
import time
import uuid
from dataclasses import dataclass
from pathlib import Path

from django.conf import settings

import fakeslurm.core
from simulation.models import ScenarioRound


@dataclass
class AgentResult:
    text: str
    score: int


class AgentBackend:
    name = ""

    def submit(self, scenario_round, agent):
        """Start writing this agent's move for the round. Returns a job id."""
        raise NotImplementedError

    def status(self, job_id):
        """Returns "queued", "running", "done" or "failed"."""
        raise NotImplementedError

    def result(self, job_id):
        """Returns the AgentResult. Only called once status() is "done"."""
        raise NotImplementedError


class PreparedBackend(AgentBackend):
    """Answers written ahead of time and stored with each scenario round.

    No AI runs. The job id carries everything needed, so nothing is kept in
    memory and any server process can answer for any job.
    """

    name = "prepared"

    def submit(self, scenario_round, agent):
        # Whole milliseconds, rounded down, so a job never appears to start in the future.
        return f"prepared:{scenario_round.pk}:{agent}:{int(time.time() * 1000)}"

    def status(self, job_id):
        started = int(job_id.split(":")[3]) / 1000
        return "done" if time.time() - started >= settings.PREPARED_DELAY_SECONDS else "running"

    def result(self, job_id):
        _, round_pk, agent, _ = job_id.split(":")
        scenario_round = ScenarioRound.objects.get(pk=round_pk)
        return AgentResult(
            text=getattr(scenario_round, f"{agent}_move"),
            score=getattr(scenario_round, f"{agent}_score"),
        )


POSTURES = {
    "hawk": "Hawkish: leans toward deterrence, firm signals and escalation.",
    "dove": "Dovish: leans toward diplomacy, off-ramps and de-escalation.",
}

# SLURM's job states, in the app's four words.
SLURM_STATES = {
    "PENDING": "queued", "CONFIGURING": "queued", "REQUEUED": "queued", "SUSPENDED": "queued",
    "RUNNING": "running", "COMPLETING": "running",
    "COMPLETED": "done",
}


class SlurmBackend(AgentBackend):
    """Each move is a job on a SLURM cluster.

      submit()  writes the request to a file and runs `sbatch` on the job
                script simulation/jobs/agent_move.py.
      status()  runs `sacct` for that job number.
      result()  reads the result file the job wrote.

    By default the commands are the stand-in scheduler in fakeslurm/, which
    runs the jobs on this computer. Setting SLURM_COMMAND to a real cluster's
    commands is all that changes here, but two things must be true there
    first: the spool folder is on a disk the cluster's nodes can also see,
    and agent_move.py's generate() calls a real model.
    """

    name = "slurm"
    JOB_SCRIPT = Path(__file__).resolve().parent / "jobs" / "agent_move.py"

    def command(self, name, *args):
        if settings.SLURM_COMMAND:
            prefix = shlex.split(settings.SLURM_COMMAND) + [name]  # e.g. "ssh me@cluster" -> ssh me@cluster sbatch ...
        else:
            prefix = [fakeslurm.core.python_exe(), "-m", "fakeslurm", name]
        done = subprocess.run(
            prefix + [str(arg) for arg in args], capture_output=True, text=True, timeout=20,
            cwd=settings.BASE_DIR, env={**os.environ, "FAKESLURM_HOME": str(settings.SLURM_SPOOL),
                                        "FAKESLURM_GPUS": str(settings.FAKE_SLURM_GPUS)},
            **fakeslurm.core.quiet_flags(),
        )
        if done.returncode != 0:
            raise RuntimeError(f"{name} failed: {done.stderr.strip() or done.stdout.strip()}")
        return done.stdout

    def paths(self, request_id):
        spool = Path(settings.SLURM_SPOOL)
        for folder in ("requests", "results", "logs"):
            (spool / folder).mkdir(parents=True, exist_ok=True)
        return spool / "requests" / f"{request_id}.json", spool / "results" / f"{request_id}.json"

    def submit(self, scenario_round, agent):
        request_id = uuid.uuid4().hex
        request, result = self.paths(request_id)
        request.write_text(json.dumps({
            "agent": agent,
            "posture": POSTURES[agent],
            "scenario": scenario_round.scenario.title,
            "round": scenario_round.number,
            "title": scenario_round.title,
            "description": scenario_round.description,
            # What the stand-in model answers with. A real model would ignore these.
            "prepared": {
                "text": getattr(scenario_round, f"{agent}_move"),
                "score": getattr(scenario_round, f"{agent}_score"),
            },
            "stand_in_seconds": settings.PREPARED_DELAY_SECONDS,
        }), encoding="utf-8")
        printed = self.command(
            "sbatch", "--parsable", f"--job-name=pl-{agent}",
            f"--output={Path(settings.SLURM_SPOOL) / 'logs' / 'slurm-%j.out'}",
            self.JOB_SCRIPT, request, result,
        )
        number = printed.strip().split(";")[0]  # "1234" or "1234;clustername"
        if not number.isdigit():
            raise RuntimeError(f"sbatch did not print a job number: {printed!r}")
        return f"slurm:{number}:{request_id}"

    def status(self, job_id):
        _, number, request_id = job_id.split(":")
        printed = self.command("sacct", "-X", "-n", "-P", "-j", number, "--format=State").strip()
        if not printed:
            return "queued"  # a real cluster's accounting can lag a moment behind sbatch
        state = printed.splitlines()[0].split("|")[0].split()[0]  # "CANCELLED by 1000" -> CANCELLED
        status = SLURM_STATES.get(state, "failed")
        if status == "done" and not self.paths(request_id)[1].exists():
            return "failed"  # the job says it finished but left no answer
        return status

    def result(self, job_id):
        _, _, request_id = job_id.split(":")
        request, result = self.paths(request_id)
        data = json.loads(result.read_text(encoding="utf-8"))
        request.unlink(missing_ok=True)
        result.unlink(missing_ok=True)
        return AgentResult(text=str(data["text"]), score=max(0, min(100, int(data["score"]))))

    def overview(self):
        """What the cluster looks like right now, for the admin's Cluster page."""
        return {
            "sinfo": self.command("sinfo"),
            "squeue": self.command("squeue"),
            "sacct": self.command("sacct", "--format=JobID,JobName,State,ExitCode,Elapsed,Start"),
        }


BACKENDS = {backend.name: backend for backend in (PreparedBackend, SlurmBackend)}


def get_backend():
    try:
        return BACKENDS[settings.AGENT_BACKEND]()
    except KeyError:
        raise ValueError(f"Unknown AGENT_BACKEND {settings.AGENT_BACKEND!r}. Choose from {sorted(BACKENDS)}.")
