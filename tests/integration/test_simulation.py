"""A whole simulation through the pages: choose, move, scores, next round, results, report, restart."""
from django.test import TestCase, override_settings

from accounts.models import User
from simulation.models import AgentMove, Run, Scenario

MOVE = (
    "Within six hours I brief the president and our allies, then authorize the brigade to deploy. "
    "I hold back strikes unless the border is crossed, to avoid escalation."
)


@override_settings(PREPARED_DELAY_SECONDS=0)
class SimulationTestCase(TestCase):
    def setUp(self):
        self.user = User.objects.create_user("student@trojans.dsu.edu")
        self.client.force_login(self.user)
        self.scenario = Scenario.objects.get(title="Baltic exercise buildup")

    def start(self, opponents="both", scenario=None):
        return self.client.post("/runs/start", {"scenario": (scenario or self.scenario).pk, "opponents": opponents})

    def play_round(self, text=MOVE):
        self.client.get("/main")
        self.client.post("/main/move", {"move": text})
        self.client.get("/main/submitted")
        return self.client.post("/main/next")


class SamplesTests(SimulationTestCase):
    def test_a_new_database_has_the_sample_scenarios_with_three_rounds_each(self):
        self.assertEqual(Scenario.objects.count(), 2)
        for scenario in Scenario.objects.all():
            self.assertEqual(list(scenario.rounds.values_list("number", flat=True)), [1, 2, 3])
            for scenario_round in scenario.rounds.all():
                self.assertTrue(scenario_round.hawk_move and scenario_round.dove_move)


class ScenarioChoiceTests(SimulationTestCase):
    def test_signed_out_visitors_are_sent_to_the_sign_in_page(self):
        self.client.logout()
        for path in ("/scenarios", "/main", "/main/submitted", "/results", "/results/report.pdf"):
            self.assertRedirects(self.client.get(path), "/", status_code=303, fetch_redirect_response=False)
        self.assertEqual(self.client.get("/api/runs/current").status_code, 401)

    def test_list_shows_published_scenarios_only(self):
        Scenario.objects.create(title="Hidden draft", summary="x", is_published=False)
        page = self.client.get("/scenarios")
        self.assertContains(page, "Baltic exercise buildup")
        self.assertContains(page, "Ransomware on the regional power grid")
        self.assertNotContains(page, "Hidden draft")

    def test_starting_opens_round_one(self):
        self.assertRedirects(self.start(), "/main", status_code=303, fetch_redirect_response=False)
        page = self.client.get("/main")
        self.assertContains(page, "Round 1 of 3")
        self.assertContains(page, "40,000 troops, 50 km from the border")
        self.assertNotContains(page, "[API call #")

    def test_unpublished_or_unknown_choices_are_refused(self):
        self.scenario.is_published = False
        self.scenario.save()
        self.assertEqual(self.start().status_code, 404)
        self.assertEqual(self.client.post("/runs/start", {"scenario": 99999, "opponents": "both"}).status_code, 404)
        self.assertFalse(Run.objects.exists())

    def test_a_bad_opponent_choice_starts_nothing(self):
        self.start(opponents="everyone")
        self.assertFalse(Run.objects.exists())

    def test_starting_again_replaces_the_earlier_run(self):
        self.start()
        self.start(scenario=Scenario.objects.get(title__startswith="Ransomware"))
        self.assertEqual(Run.objects.filter(user=self.user).count(), 1)
        self.assertContains(self.client.get("/main"), "The control room goes dark")


class RoundTests(SimulationTestCase):
    def test_agent_jobs_start_when_the_round_opens_not_when_the_move_is_sent(self):
        self.start()
        self.assertEqual(AgentMove.objects.count(), 2)
        self.assertTrue(all(move.job_id for move in AgentMove.objects.all()))

    def test_agents_moves_are_hidden_until_the_student_submits(self):
        self.start()
        hawk_text = self.scenario.rounds.get(number=1).hawk_move
        self.assertNotContains(self.client.get("/main"), hawk_text[:40])
        # The scores page isn't reachable before submitting either.
        self.assertRedirects(self.client.get("/main/submitted"), "/main", status_code=303, fetch_redirect_response=False)
        self.client.post("/main/move", {"move": MOVE})
        self.assertContains(self.client.get("/main/submitted"), hawk_text[:40])

    def test_submitting_shows_the_move_the_scores_and_feedback(self):
        self.start()
        self.assertRedirects(self.client.post("/main/move", {"move": MOVE}), "/main/submitted",
                             status_code=303, fetch_redirect_response=False)
        page = self.client.get("/main/submitted")
        self.assertContains(page, "I brief the president")
        self.assertContains(page, "Feedback on your move")
        self.assertContains(page, "Next round")
        play = Run.objects.get().plays.get()
        self.assertContains(page, f'<p class="score__value">{play.score}</p>', html=True)

    def test_an_empty_move_is_refused(self):
        self.start()
        self.assertRedirects(self.client.post("/main/move", {"move": "   "}), "/main?error=empty",
                             status_code=303, fetch_redirect_response=False)
        self.assertContains(self.client.get("/main?error=empty"), "Write your move before submitting.")
        self.assertFalse(Run.objects.get().plays.get().is_submitted)

    def test_a_submitted_move_cannot_be_changed(self):
        self.start()
        self.client.post("/main/move", {"move": MOVE})
        self.client.post("/main/move", {"move": "Something else entirely."})
        self.assertEqual(Run.objects.get().plays.get().move_text, MOVE)

    def test_a_move_is_shown_as_text_never_as_html(self):
        self.start()
        self.client.post("/main/move", {"move": "<script>alert(1)</script> " + MOVE})
        page = self.client.get("/main/submitted")
        self.assertNotContains(page, "<script>alert(1)</script>")
        self.assertContains(page, "&lt;script&gt;alert(1)&lt;/script&gt;")

    def test_a_very_long_move_is_cut_to_the_limit(self):
        self.start()
        self.client.post("/main/move", {"move": "a" * 9000})
        self.assertEqual(len(Run.objects.get().plays.get().move_text), 4000)

    @override_settings(PREPARED_DELAY_SECONDS=600)
    def test_while_agents_are_still_working_the_page_waits_and_next_is_refused(self):
        self.start()
        self.client.post("/main/move", {"move": MOVE})
        page = self.client.get("/main/submitted")
        self.assertContains(page, "Still writing its move")
        self.assertContains(page, 'http-equiv="refresh"')
        self.assertNotContains(page, 'action="/main/next"')
        self.client.post("/main/next")
        self.assertEqual(Run.objects.get().current_round, 1)

    def test_next_is_refused_before_the_move_is_submitted(self):
        self.start()
        self.client.post("/main/next")
        self.assertEqual(Run.objects.get().current_round, 1)

    def test_one_opponent_means_one_agent_everywhere(self):
        self.start(opponents="hawk")
        self.assertEqual(list(AgentMove.objects.values_list("agent", flat=True)), ["hawk"])
        self.assertNotContains(self.client.get("/main"), "Dovish AI")
        self.client.post("/main/move", {"move": MOVE})
        self.assertNotContains(self.client.get("/main/submitted"), "Dovish AI")

    def test_another_students_run_is_never_shown(self):
        self.start()
        self.client.post("/main/move", {"move": MOVE})
        other = User.objects.create_user("other@trojans.dsu.edu")
        self.client.force_login(other)
        self.assertRedirects(self.client.get("/main"), "/scenarios", status_code=303, fetch_redirect_response=False)
        self.assertEqual(self.client.get("/api/runs/current").status_code, 404)


class WholeRunTests(SimulationTestCase):
    def finish(self, opponents="both"):
        self.start(opponents)
        for _ in range(3):
            response = self.play_round()
        return response

    def test_three_rounds_lead_to_the_results(self):
        self.start()
        self.assertRedirects(self.play_round(), "/main", status_code=303, fetch_redirect_response=False)
        page = self.client.get("/main")
        self.assertContains(page, "Round 2 of 3")
        self.assertContains(page, "A drone crosses the line")
        self.assertContains(page, "Round 1</span>")  # previous rounds list
        self.play_round()
        self.assertContains(self.client.get("/main"), "Round 3 of 3")
        self.client.post("/main/move", {"move": MOVE})
        self.assertContains(self.client.get("/main/submitted"), "See your results")
        self.assertRedirects(self.client.post("/main/next"), "/results", status_code=303, fetch_redirect_response=False)

    def test_results_page_shows_averages_rounds_and_rubric(self):
        self.finish()
        page = self.client.get("/results")
        self.assertContains(page, "Your final results")
        self.assertContains(page, "Complete · 3 of 3")
        for number in (1, 2, 3):
            self.assertContains(page, f"<td>Round {number}</td>", html=True)
        for criterion in ("Specific actions", "Timing and sequencing", "Coordination and communication",
                          "Risk and restraint"):
            self.assertContains(page, criterion)
        hawk_average = round((78 + 81 + 72) / 3)
        self.assertContains(page, f'<p class="tile__value">{hawk_average}</p>', html=True)
        self.assertNotContains(page, "[API call #")

    def test_results_are_not_available_before_the_last_round(self):
        self.start()
        self.assertRedirects(self.client.get("/results"), "/main", status_code=303, fetch_redirect_response=False)
        self.assertRedirects(self.client.get("/results/report.pdf"), "/main", status_code=303,
                             fetch_redirect_response=False)

    def test_finished_run_sends_the_round_pages_to_the_results(self):
        self.finish()
        for path in ("/main", "/main/submitted"):
            self.assertRedirects(self.client.get(path), "/results", status_code=303, fetch_redirect_response=False)

    def test_report_downloads_as_a_pdf(self):
        self.finish()
        response = self.client.get("/results/report.pdf")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Type"], "application/pdf")
        self.assertIn("attachment", response["Content-Disposition"])
        self.assertTrue(response.content.startswith(b"%PDF"))
        self.assertGreater(len(response.content), 2000)

    def test_report_survives_markup_in_a_move(self):
        self.start(opponents="dove")
        for _ in range(3):
            self.play_round("<b>bold</b> & <para> tags " + MOVE)
        self.assertEqual(self.client.get("/results/report.pdf").status_code, 200)

    def test_restart_clears_everything_and_returns_to_round_one(self):
        self.start()
        self.play_round()
        self.client.get("/main")
        self.assertRedirects(self.client.post("/main/restart"), "/main", status_code=303, fetch_redirect_response=False)
        run = Run.objects.get()
        self.assertEqual(run.current_round, 1)
        self.assertEqual(run.plays.count(), 1)
        self.assertFalse(run.plays.get().is_submitted)
        self.assertContains(self.client.get("/main"), "None yet.")

    def test_current_run_api(self):
        self.start()
        self.play_round()
        data = self.client.get("/api/runs/current").json()
        self.assertEqual(data["round"], 2)
        self.assertEqual(data["rounds"], 3)
        self.assertEqual(data["opponents"], ["hawk", "dove"])
        self.assertEqual(data["history"][0]["hawk"], 78)
        self.assertFalse(data["finished"])


class RequestRuleTests(SimulationTestCase):
    def test_changes_need_post(self):
        self.start()
        for path in ("/runs/start", "/main/move", "/main/next", "/main/restart"):
            self.assertEqual(self.client.get(path).status_code, 405, path)

    def test_changes_need_a_csrf_token(self):
        from django.test import Client

        strict = Client(enforce_csrf_checks=True)
        strict.force_login(self.user)
        for path in ("/runs/start", "/main/move", "/main/next", "/main/restart"):
            self.assertEqual(strict.post(path).status_code, 403, path)

    def test_deleting_a_student_deletes_their_run(self):
        self.start()
        self.client.post("/main/move", {"move": MOVE})
        self.user.delete()
        self.assertFalse(Run.objects.exists())
        self.assertFalse(AgentMove.objects.exists())
