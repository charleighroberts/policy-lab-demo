from django.db import migrations

from simulation.sample_scenarios import SCENARIOS


def add_samples(apps, schema_editor):
    Scenario = apps.get_model("simulation", "Scenario")
    ScenarioRound = apps.get_model("simulation", "ScenarioRound")
    for item in SCENARIOS:
        scenario, created = Scenario.objects.get_or_create(title=item["title"], defaults={"summary": item["summary"]})
        if not created:
            continue
        for number, round_data in enumerate(item["rounds"], start=1):
            ScenarioRound.objects.create(scenario=scenario, number=number, **round_data)


def remove_samples(apps, schema_editor):
    Scenario = apps.get_model("simulation", "Scenario")
    Scenario.objects.filter(title__in=[item["title"] for item in SCENARIOS], runs__isnull=True).delete()


class Migration(migrations.Migration):
    dependencies = [("simulation", "0001_initial")]
    operations = [migrations.RunPython(add_samples, remove_samples)]
