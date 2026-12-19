# Product valid_from/valid_until become dates: the shop's day (SHOP_TIME_ZONE) each moment fell on.
# valid_until was already inclusive (on sale while now <= valid_until), so its day stays the last day.
from zoneinfo import ZoneInfo

from django.conf import settings
from django.db import migrations, models


def zone():
    ZoneInfo(settings.SHOP_TIME_ZONE)  # refuses anything that isn't a time zone name before it goes into SQL
    return settings.SHOP_TIME_ZONE.replace("'", "")


def to_dates(apps, schema_editor):
    tz = zone()
    schema_editor.execute(
        "ALTER TABLE products_product "
        f"ALTER COLUMN valid_from TYPE date USING (valid_from AT TIME ZONE '{tz}')::date, "
        f"ALTER COLUMN valid_until TYPE date USING (valid_until AT TIME ZONE '{tz}')::date"
    )


def to_moments(apps, schema_editor):
    tz = zone()
    schema_editor.execute(
        "ALTER TABLE products_product "
        f"ALTER COLUMN valid_from TYPE timestamptz USING valid_from::timestamp AT TIME ZONE '{tz}', "
        f"ALTER COLUMN valid_until TYPE timestamptz "
        f"USING (valid_until + 1)::timestamp AT TIME ZONE '{tz}' - interval '1 microsecond'"
    )


class Migration(migrations.Migration):

    dependencies = [
        ("products", "0008_attribute_codes"),
    ]

    operations = [
        migrations.SeparateDatabaseAndState(
            database_operations=[migrations.RunPython(to_dates, to_moments)],
            state_operations=[
                migrations.AlterField(
                    model_name="product",
                    name="valid_from",
                    field=models.DateField(blank=True, help_text="First day the product is on sale (the shop's day, SHOP_TIME_ZONE).", null=True, verbose_name="Valid from"),
                ),
                migrations.AlterField(
                    model_name="product",
                    name="valid_until",
                    field=models.DateField(blank=True, help_text="Last day the product is on sale (inclusive).", null=True, verbose_name="Valid until"),
                ),
            ],
        ),
    ]
