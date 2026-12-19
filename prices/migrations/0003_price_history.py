from datetime import timedelta

from django.db import migrations, models
import django.db.models.deletion


def backfill(apps, schema_editor):
    """
    Prices turned off before this migration: their last change (updated_at) was turning them off. A price
    added for the same product within two seconds after that replaced it (the dashboard's Edit and
    "change from a date" do both in one go; for the latter, the new amount's price, the latest added).
    """
    Price = apps.get_model("prices", "Price")
    for price in Price.objects.filter(is_active=False, deactivated_at__isnull=True):
        price.deactivated_at = price.updated_at
        price.replaced_by = (
            Price.objects.filter(product_id=price.product_id, created_at__gte=price.updated_at,
                                 created_at__lte=price.updated_at + timedelta(seconds=2))
            .exclude(pk=price.pk).order_by("-created_at").first()
        )
        price.save(update_fields=["deactivated_at", "replaced_by"])


class Migration(migrations.Migration):

    dependencies = [
        ("prices", "0002_price_dates"),
    ]

    operations = [
        migrations.AddField(
            model_name="price",
            name="deactivated_at",
            field=models.DateTimeField(blank=True, editable=False, null=True,
                                       help_text="When the price was turned off; set and cleared with is_active."),
        ),
        migrations.AddField(
            model_name="price",
            name="replaced_by",
            field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL,
                                    related_name="replaced", to="prices.price",
                                    help_text="The price added in its place, when it was turned off to change it."),
        ),
        migrations.RunPython(backfill, migrations.RunPython.noop),
    ]
