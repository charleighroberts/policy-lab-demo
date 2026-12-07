"""The rules of a run: starting, moving, scoring, going to the next round, restarting."""
import logging

from django.db import transaction
from django.utils import timezone

from simulation import grader
from simulation.agents import get_backend
from simulation.models import AgentMove, RoundPlay, Run

logger = logging.getLogger(__name__)

Status = AgentMove.Status


def current_run(user):
    return Run.objects.filter(user=user).select_related("scenario").first()


@transaction.atomic
def start_run(user, scenario, opponents):
    """Begin a new run. A student has one run at a time, so earlier ones are deleted."""
    Run.objects.filter(user=user).delete()
    run = Run.objects.create(user=user, scenario=scenario, opponents=opponents)
    open_round(run)
    return run


def open_round(run):
    """The play for the run's current round. Creating it starts the agents' jobs,
    so their moves are being written while the student is still reading."""
    play, created = RoundPlay.objects.get_or_create(run=run, number=run.current_round)
    if created:
        scenario_round = run.scenario.rounds.get(number=run.current_round)
        backend = get_backend()
        for agent in run.agents:
            move = AgentMove(play=play, agent=agent, backend=backend.name)
            try:
                move.job_id = backend.submit(scenario_round, agent)
            except Exception:
                logger.exception("Could not start the %s job for run %s round %s", agent, run.pk, play.number)
                move.status = Status.FAILED
            move.save()
    return play


def refresh_agents(play):
    """Ask the back end about unfinished jobs and save any that finished.
    Returns True when no job is still pending."""
    backend = get_backend()
    pending = False
    for move in play.agent_moves.filter(status__in=[Status.QUEUED, Status.RUNNING]):
        try:
            move.status = backend.status(move.job_id)
            if move.status == Status.DONE:
                result = backend.result(move.job_id)
                move.text = result.text
                move.score = result.score
                move.completed_at = timezone.now()
        except Exception:
            logger.exception("Could not refresh job %s", move.job_id)
            move.status = Status.FAILED
        move.save()
        pending = pending or move.is_pending
    return not pending


def submit_move(play, text):
    """Lock in the student's move and grade it. A submitted move can't be changed."""
    if play.is_submitted:
        return False
    result = grader.grade(text)
    play.move_text = text
    play.submitted_at = timezone.now()
    play.score = result.score
    play.criteria = result.criteria
    play.feedback = result.feedback
    play.save()
    return True


def advance(run):
    """Go to the next round, or finish the run after the last one."""
    if run.current_round >= run.scenario.rounds.count():
        run.finished_at = timezone.now()
        run.save(update_fields=["finished_at"])
    else:
        run.current_round += 1
        run.save(update_fields=["current_round"])
        open_round(run)


@transaction.atomic
def restart(run):
    """Clear every round, score and agent move, and go back to round 1."""
    run.plays.all().delete()
    run.current_round = 1
    run.finished_at = None
    run.save(update_fields=["current_round", "finished_at"])
    open_round(run)


# ---------- What the pages show ----------

def scores_for(play):
    """{"you": 71, "hawk": 80, "dove": None} for one round. None = no score (yet)."""
    scores = {"you": play.score, "hawk": None, "dove": None}
    for move in play.agent_moves.all():
        scores[move.agent] = move.score
    return scores


def history(run, before=None):
    """Completed rounds, oldest first: [{"number": 1, "you": .., "hawk": .., "dove": ..}]."""
    plays = run.plays.filter(submitted_at__isnull=False).prefetch_related("agent_moves")
    if before is not None:
        plays = plays.filter(number__lt=before)
    return [{"number": play.number, **scores_for(play)} for play in plays]


def average(values):
    values = [value for value in values if value is not None]
    return round(sum(values) / len(values)) if values else None


def results(run):
    """Everything the results page and the report need."""
    rounds = history(run)
    averages = {who: average(row[who] for row in rounds) for who in ("you", "hawk", "dove")}

    totals = {}
    for play in run.plays.filter(submitted_at__isnull=False):
        for item in play.criteria:
            totals.setdefault(item["name"], []).append(item["score"])
    criteria = [{"name": name, "score": average(scores), "note": ""} for name, scores in totals.items()]
    if criteria and max(c["score"] for c in criteria) != min(c["score"] for c in criteria):
        max(criteria, key=lambda c: c["score"])["note"] = "Your strongest area"
        min(criteria, key=lambda c: c["score"])["note"] = "Needs the most work"

    rivals = [(AgentMove.Agent(agent).label, averages[agent]) for agent in run.agents if averages[agent] is not None]
    beaten = [name for name, score in rivals if averages["you"] is not None and averages["you"] > score]
    if not rivals or averages["you"] is None:
        summary = "The simulation is complete."
    elif len(beaten) == len(rivals):
        summary = f"You finished ahead of {' and '.join(beaten)} on the grader's rubric."
    elif beaten:
        summary = f"You finished ahead of {beaten[0]}, and behind the other agent."
    else:
        summary = f"You finished behind {' and '.join(name for name, _ in rivals)} on the grader's rubric."

    weakest = next((c for c in criteria if c["note"] == "Needs the most work"), None)
    grader_summary = (
        f"Across {len(rounds)} rounds your average was {averages['you']}. "
        + (f"The area to work on is {weakest['name'].lower()}." if weakest else "Your scores were even across the rubric.")
    ) if rounds else ""

    return {
        "rounds": rounds,
        "averages": averages,
        "criteria": criteria,
        "summary": summary,
        "grader_summary": grader_summary,
    }
