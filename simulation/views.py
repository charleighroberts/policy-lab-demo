"""Simulation pages. The numbers (#2, #4, ...) are the API calls the page mockups asked for."""
from functools import wraps

from django.conf import settings
from django.http import Http404, HttpResponse, HttpResponseRedirect, JsonResponse
from django.shortcuts import get_object_or_404, render
from django.urls import reverse
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.decorators.http import require_GET, require_POST

from simulation import grader, report, services
from simulation.agents import get_backend
from simulation.models import Run, Scenario


def see_other(name, query=""):
    response = HttpResponseRedirect(reverse(name) + query)
    response.status_code = 303
    return response


def signed_in_page(view):
    """Send signed-out visitors to the sign-in page. Opening a page counts as activity."""
    @wraps(view)
    @never_cache
    @ensure_csrf_cookie
    def wrapper(request, *args, **kwargs):
        if not request.user.is_authenticated:
            return see_other("home")
        request.session.modified = True
        return view(request, *args, **kwargs)
    return wrapper


def build_info(request):
    """For every page: which agent back end is in use (pages/_header.html says so)."""
    return {"agent_backend": settings.AGENT_BACKEND}


STANCES = {"hawk": "Escalation-leaning", "dove": "De-escalation-leaning"}


def page_context(run, **extra):
    total = run.scenario.rounds.count()
    return {
        "run": run,
        "scenario": run.scenario,
        "total_rounds": total,
        # The header's pill and whether it offers "Restart simulation".
        "pill": f"Complete · {total} of {total}" if run.is_finished else f"Round {run.current_round} of {total}",
        "can_restart": not run.is_finished,
        "opponents": [
            {"key": agent.value, "name": agent.label, "stance": STANCES[agent.value]} for agent in run.agents
        ],
        **extra,
    }


# ---------- Choosing a scenario ----------

@require_GET
@signed_in_page
def scenarios(request):
    run = services.current_run(request.user)
    return render(request, "scenarios.html", {
        "scenarios": Scenario.objects.filter(is_published=True, rounds__isnull=False).distinct(),
        "opponent_choices": Run.Opponents.choices,
        "run": run if run and not run.is_finished else None,
    })


@require_POST
@signed_in_page
def start(request):
    """#12. Start a new run of the chosen scenario."""
    scenario = get_object_or_404(Scenario, pk=request.POST.get("scenario") or 0, is_published=True)
    opponents = request.POST.get("opponents")
    if opponents not in Run.Opponents.values or not scenario.rounds.exists():
        return see_other("scenarios")
    services.start_run(request.user, scenario, opponents)
    return see_other("main")


# ---------- Playing a round ----------

@require_GET
@signed_in_page
def main_page(request):
    """Before submitting: the scenario for this round and the box for your move."""
    run = services.current_run(request.user)
    if run is None:
        return see_other("scenarios")
    if run.is_finished:
        return see_other("results")
    play = services.open_round(run)
    if play.is_submitted:
        return see_other("submitted")
    return render(request, "main.html", page_context(
        run,
        play=play,
        round=run.scenario.rounds.get(number=run.current_round),
        history=services.history(run),
        empty_error=request.GET.get("error") == "empty",
        max_chars=grader.MAX_MOVE_CHARS,
    ))


@require_POST
@signed_in_page
def submit_move(request):
    """#4. Lock in the move, then show the round's scores."""
    run = services.current_run(request.user)
    if run is None or run.is_finished:
        return see_other("main")
    text = (request.POST.get("move") or "").strip()[:grader.MAX_MOVE_CHARS]
    if not text:
        return see_other("main", "?error=empty")
    services.submit_move(services.open_round(run), text)
    return see_other("submitted")


@require_GET
@signed_in_page
def submitted(request):
    """After submitting: what each agent did, and the grader's scores."""
    run = services.current_run(request.user)
    if run is None:
        return see_other("scenarios")
    if run.is_finished:
        return see_other("results")
    play = services.open_round(run)
    if not play.is_submitted:
        return see_other("main")
    agents_done = services.refresh_agents(play)
    total = run.scenario.rounds.count()
    context = page_context(
        run,
        play=play,
        round=run.scenario.rounds.get(number=run.current_round),
        agents_done=agents_done,
        history=services.history(run, before=play.number),
        rounds_left=total - play.number,
        is_last_round=play.number >= total,
    )
    moves = {move.agent: move for move in play.agent_moves.all()}
    for opponent in context["opponents"]:
        opponent["move"] = moves.get(opponent["key"])
    return render(request, "main-submitted.html", context)


@require_POST
@signed_in_page
def next_round(request):
    """#5. Go to the next round, or to the results after the last one."""
    run = services.current_run(request.user)
    if run is None or run.is_finished:
        return see_other("main")
    play = services.open_round(run)
    if not play.is_submitted or not services.refresh_agents(play):
        return see_other("main")
    services.advance(run)
    return see_other("results" if run.is_finished else "main")


@require_POST
@signed_in_page
def restart(request):
    """#6. Clear everything and go back to round 1."""
    run = services.current_run(request.user)
    if run is None:
        return see_other("scenarios")
    services.restart(run)
    return see_other("main")


# ---------- Results ----------

def finished_run(request):
    run = services.current_run(request.user)
    return run if run is not None and run.is_finished else None


@require_GET
@signed_in_page
def results(request):
    """#10. Final results once every round is played."""
    run = finished_run(request)
    if run is None:
        return see_other("main")
    return render(request, "results.html", page_context(run, **services.results(run)))


@require_GET
@signed_in_page
def report_pdf(request):
    """#11. The report as a PDF download."""
    run = finished_run(request)
    if run is None:
        return see_other("main")
    response = HttpResponse(report.build(run), content_type="application/pdf")
    response["Content-Disposition"] = 'attachment; filename="policy-lab-report.pdf"'
    return response


@require_GET
@never_cache
def api_current_run(request):
    """#2. The round counter and earlier rounds' scores, as JSON."""
    from accounts.views import not_signed_in

    if not request.user.is_authenticated:
        return not_signed_in(request)
    run = services.current_run(request.user)
    if run is None:
        return JsonResponse({"error": "no_run"}, status=404)
    return JsonResponse({
        "scenario": run.scenario.title,
        "round": run.current_round,
        "rounds": run.scenario.rounds.count(),
        "finished": run.is_finished,
        "opponents": run.agents,
        "history": services.history(run),
    })


@require_GET
@signed_in_page
def cluster(request):
    """Admins only: what the job queue looks like right now (sinfo, squeue, sacct)."""
    backend = get_backend()
    if not request.user.is_staff or not hasattr(backend, "overview"):
        raise Http404
    return render(request, "cluster.html", {
        **backend.overview(),
        "stand_in": not settings.SLURM_COMMAND,
        "gpus": settings.FAKE_SLURM_GPUS,
    })
