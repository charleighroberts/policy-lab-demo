"""Admin pages: scenarios and their rounds, and who has played what."""
from django.contrib import admin

from simulation.models import RoundPlay, Run, Scenario, ScenarioRound


class ScenarioRoundInline(admin.StackedInline):
    model = ScenarioRound
    extra = 0


@admin.register(Scenario)
class ScenarioAdmin(admin.ModelAdmin):
    list_display = ("title", "is_published", "round_count", "created_at")
    list_filter = ("is_published",)
    inlines = [ScenarioRoundInline]

    @admin.display(description="Rounds")
    def round_count(self, scenario):
        return scenario.rounds.count()


class RoundPlayInline(admin.TabularInline):
    model = RoundPlay
    extra = 0
    fields = ("number", "score", "submitted_at")
    readonly_fields = fields
    can_delete = False

    def has_add_permission(self, request, obj=None):
        return False


@admin.register(Run)
class RunAdmin(admin.ModelAdmin):
    """Usage: one row per student's current run."""

    list_display = ("user", "scenario", "opponents", "current_round", "created_at", "finished_at")
    list_filter = ("scenario", "opponents")
    readonly_fields = ("user", "scenario", "opponents", "current_round", "created_at", "finished_at")
    inlines = [RoundPlayInline]

    def has_add_permission(self, request):
        return False
