"""Backfill a promo for groups created before promos existed, then make the promo mandatory."""
import django.db.models.deletion
from django.db import migrations, models

DEFAULT_PROMO = "Promo à classer"


def assign_default_promo(apps, schema_editor):
    Group = apps.get_model("academics", "Group")
    Promo = apps.get_model("academics", "Promo")
    orphans = Group.objects.filter(promo__isnull=True)
    if orphans.exists():
        promo, _ = Promo.objects.get_or_create(name=DEFAULT_PROMO, defaults={"order": 999})
        orphans.update(promo=promo)


class Migration(migrations.Migration):
    dependencies = [("academics", "0005_promo_section")]

    operations = [
        migrations.RunPython(assign_default_promo, migrations.RunPython.noop),
        migrations.AlterField(
            model_name="group",
            name="promo",
            field=models.ForeignKey(
                on_delete=django.db.models.deletion.PROTECT, related_name="groups", to="academics.promo",
            ),
        ),
    ]
