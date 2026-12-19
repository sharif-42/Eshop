# Price windows become whole days, both ends included, in the shop's time zone (SHOP_TIME_ZONE).
# The old end was exclusive, so the last day is the day of the moment just before it. Active windows
# that now share a day (one ended and the next began on the same day) are trimmed: the later one starts
# a day after; one left with no days is turned off.
from datetime import timedelta
from zoneinfo import ZoneInfo

import django.contrib.postgres.constraints
import django.contrib.postgres.fields.ranges
from django.conf import settings
from django.db import migrations, models

import prices.models.price


def zone():
    ZoneInfo(settings.SHOP_TIME_ZONE)  # refuses anything that isn't a time zone name before it goes into SQL
    return settings.SHOP_TIME_ZONE.replace("'", "")


def to_dates(apps, schema_editor):
    tz = zone()
    schema_editor.execute(
        "ALTER TABLE prices_price "
        f"ALTER COLUMN valid_from TYPE date USING (valid_from AT TIME ZONE '{tz}')::date, "
        f"ALTER COLUMN valid_until TYPE date USING GREATEST("
        f"((valid_until - interval '1 microsecond') AT TIME ZONE '{tz}')::date, "
        f"(valid_from AT TIME ZONE '{tz}')::date)"
    )


def to_moments(apps, schema_editor):
    tz = zone()
    schema_editor.execute(
        "ALTER TABLE prices_price "
        f"ALTER COLUMN valid_from TYPE timestamptz USING valid_from::timestamp AT TIME ZONE '{tz}', "
        f"ALTER COLUMN valid_until TYPE timestamptz USING (valid_until + 1)::timestamp AT TIME ZONE '{tz}'"
    )


def trim_shared_days(apps, schema_editor):
    Price = apps.get_model("prices", "Price")
    last_day = {}
    for price in Price.objects.filter(is_active=True).order_by("product_id", "valid_from", "id"):
        previous = last_day.get(price.product_id)
        if previous is not None and price.valid_from <= previous:
            price.valid_from = previous + timedelta(days=1)
            if price.valid_from > price.valid_until:
                Price.objects.filter(pk=price.pk).update(is_active=False)
                continue
            Price.objects.filter(pk=price.pk).update(valid_from=price.valid_from)
        last_day[price.product_id] = price.valid_until


class Migration(migrations.Migration):

    dependencies = [
        ("prices", "0001_initial"),
    ]

    operations = [
        migrations.RemoveConstraint(model_name="price", name="price_no_overlapping_active_windows"),
        migrations.RemoveConstraint(model_name="price", name="price_valid_until_after_valid_from"),
        migrations.SeparateDatabaseAndState(
            database_operations=[migrations.RunPython(to_dates, to_moments)],
            state_operations=[
                migrations.AlterField(
                    model_name="price",
                    name="valid_from",
                    field=models.DateField(help_text="First day of the price (inclusive).", verbose_name="Valid from"),
                ),
                migrations.AlterField(
                    model_name="price",
                    name="valid_until",
                    field=models.DateField(help_text="Last day of the price (inclusive).", verbose_name="Valid until"),
                ),
            ],
        ),
        migrations.RunPython(trim_shared_days, migrations.RunPython.noop),
        migrations.AddConstraint(
            model_name="price",
            constraint=models.CheckConstraint(condition=models.Q(("valid_until__gte", models.F("valid_from"))), name="price_valid_until_not_before_valid_from"),
        ),
        migrations.AddConstraint(
            model_name="price",
            constraint=django.contrib.postgres.constraints.ExclusionConstraint(condition=models.Q(("is_active", True)), expressions=[("product", "="), (prices.models.price.DateRange("valid_from", "valid_until", django.contrib.postgres.fields.ranges.RangeBoundary(inclusive_upper=True)), "&&")], name="price_no_overlapping_active_windows"),
        ),
    ]
