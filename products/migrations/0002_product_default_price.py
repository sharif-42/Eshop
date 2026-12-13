from decimal import Decimal

import django.core.validators
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("products", "0001_initial"),
    ]

    operations = [
        migrations.AddField(
            model_name="product",
            name="default_price",
            field=models.DecimalField(
                decimal_places=5,
                default=Decimal("0.00000"),
                help_text="Price used when no active Price covers the current time.",
                max_digits=12,
                validators=[django.core.validators.MinValueValidator(Decimal("0"))],
            ),
            # Existing rows get 0.00; the field keeps no default afterwards.
            preserve_default=False,
        ),
    ]
