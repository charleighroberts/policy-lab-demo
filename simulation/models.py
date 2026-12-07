"""Scenarios, and one student's run through a scenario."""
from django.conf import settings
from django.db import models


class Scenario(models.Model):
    """A crisis played over several rounds. Admins add and edit these."""

    title = models.CharField(max_length=200)
    summary = models.TextField(help_text="One or two sentences shown on the scenario list.")
    is_published = models.BooleanField(default=True, help_text="Unpublished scenarios are hidden from students.")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["title"]

    def __str__(self):
        return self.title


class ScenarioRound(models.Model):
    """One round of a scenario, with the answers the prepared agents give."""

    scenario = models.ForeignKey(Scenario, on_delete=models.CASCADE, related_name="rounds")
    number = models.PositiveSmallIntegerField()
    title = models.CharField(max_length=200)
    description = models.TextField(help_text="What the student reads before writing a move.")
    # Used only by the "prepared" agent back end. Real models write their own.
    hawk_move = models.TextField(blank=True)
    hawk_score = models.PositiveSmallIntegerField(default=70)
    dove_move = models.TextField(blank=True)
    dove_score = models.PositiveSmallIntegerField(default=70)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["scenario", "number"]
        constraints = [models.UniqueConstraint(fields=["scenario", "number"], name="one_round_per_number")]

    def __str__(self):
        return f"{self.scenario} round {self.number}"


class Run(models.Model):
    """One student playing one scenario. A student has one run at a time."""

    class Opponents(models.TextChoices):
        BOTH = "both", "Hawkish and Dovish"
        HAWK = "hawk", "Hawkish only"
        DOVE = "dove", "Dovish only"

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="runs")
    scenario = models.ForeignKey(Scenario, on_delete=models.PROTECT, related_name="runs")
    opponents = models.CharField(max_length=4, choices=Opponents.choices, default=Opponents.BOTH)
    current_round = models.PositiveSmallIntegerField(default=1)
    created_at = models.DateTimeField(auto_now_add=True)
    finished_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.user} - {self.scenario}"

    @property
    def is_finished(self):
        return self.finished_at is not None

    @property
    def agents(self):
        """The agents in this run, in display order."""
        if self.opponents == self.Opponents.BOTH:
            return [AgentMove.Agent.HAWK, AgentMove.Agent.DOVE]
        return [AgentMove.Agent(self.opponents)]

    @property
    def has_hawk(self):
        return AgentMove.Agent.HAWK in self.agents

    @property
    def has_dove(self):
        return AgentMove.Agent.DOVE in self.agents


class RoundPlay(models.Model):
    """The student's move in one round, and the grader's verdict on it."""

    run = models.ForeignKey(Run, on_delete=models.CASCADE, related_name="plays")
    number = models.PositiveSmallIntegerField()
    started_at = models.DateTimeField(auto_now_add=True)
    move_text = models.TextField(blank=True)
    submitted_at = models.DateTimeField(null=True, blank=True)
    score = models.PositiveSmallIntegerField(null=True, blank=True)
    feedback = models.TextField(blank=True)
    # [{"name": "Specific actions", "score": 74}, ...]
    criteria = models.JSONField(default=list, blank=True)

    class Meta:
        ordering = ["number"]
        constraints = [models.UniqueConstraint(fields=["run", "number"], name="one_play_per_round")]

    @property
    def is_submitted(self):
        return self.submitted_at is not None


class AgentMove(models.Model):
    """One agent's move in one round. It is a job: started early, finished later."""

    class Agent(models.TextChoices):
        HAWK = "hawk", "Hawkish AI"
        DOVE = "dove", "Dovish AI"

    class Status(models.TextChoices):
        QUEUED = "queued", "Queued"
        RUNNING = "running", "Running"
        DONE = "done", "Done"
        FAILED = "failed", "Failed"

    play = models.ForeignKey(RoundPlay, on_delete=models.CASCADE, related_name="agent_moves")
    agent = models.CharField(max_length=4, choices=Agent.choices)
    job_id = models.CharField(max_length=200, blank=True)
    status = models.CharField(max_length=8, choices=Status.choices, default=Status.QUEUED)
    backend = models.CharField(max_length=50, blank=True)
    text = models.TextField(blank=True)
    score = models.PositiveSmallIntegerField(null=True, blank=True)
    submitted_at = models.DateTimeField(auto_now_add=True)
    completed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["id"]
        constraints = [models.UniqueConstraint(fields=["play", "agent"], name="one_move_per_agent")]

    @property
    def is_pending(self):
        return self.status in (self.Status.QUEUED, self.Status.RUNNING)
