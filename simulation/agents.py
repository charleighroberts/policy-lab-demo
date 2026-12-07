"""Where the agents' moves come from.

The rest of the app only uses the three methods on AgentBackend. A move is a
job: submit() starts it and returns a job id, status() says how far along it
is, result() returns the finished move. That is how a GPU cluster works too,
so a real back end can replace the prepared one without touching any page.
"""
import time
from dataclasses import dataclass

from django.conf import settings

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


class SlurmBackend(AgentBackend):
    """Real models on a GPU cluster, through the SLURM job scheduler. NOT WRITTEN.

    What each method would do once there is a cluster account to test against:
      submit()  run `sbatch` with a job script that loads the model and writes
                the move to a file; the job id is the number sbatch prints.
      status()  run `squeue` / `sacct` for that job id and map PENDING to
                "queued", RUNNING to "running", COMPLETED to "done", and
                anything else to "failed".
      result()  read the output file the job wrote.
    It needs: an account on the cluster, an SSH key for this app, a model
    chosen and downloaded there, and the cluster owner's permission.
    """

    name = "slurm"

    def submit(self, scenario_round, agent):
        raise NotImplementedError("The SLURM back end is not written. Set AGENT_BACKEND=prepared.")


BACKENDS = {backend.name: backend for backend in (PreparedBackend, SlurmBackend)}


def get_backend():
    try:
        return BACKENDS[settings.AGENT_BACKEND]()
    except KeyError:
        raise ValueError(f"Unknown AGENT_BACKEND {settings.AGENT_BACKEND!r}. Choose from {sorted(BACKENDS)}.")
