from decimal import Decimal

from django.core.validators import MinValueValidator
from django.db import models
from django.utils.translation import gettext_lazy as _

from common.models.base import BaseModel


class DeliveryOption(BaseModel):
    """
    A way to deliver an order (e.g. standard, instant), edited in the admin. Orders copy the
    option's code, name and charge at checkout, so options are deactivated rather than deleted.
    """

    name = models.CharField(max_length=64)
    description = models.CharField(
        max_length=255, blank=True, default="", help_text=_("Shown to the customer, e.g. 'Same day, order before 3 pm'."),
    )
    charge = models.DecimalField(
        max_digits=12, decimal_places=5, default=Decimal("0"), validators=[MinValueValidator(Decimal("0"))],
        help_text=_("Delivery charge in BDT."),
    )
    districts = models.ManyToManyField(
        "locations.District", blank=True, related_name="delivery_options",
        help_text=_("Districts this option delivers to. Leave empty for every district."),
    )
    sort_order = models.PositiveIntegerField(default=0, help_text=_("Lower comes first; the first available is the default."))

    class Meta:
        ordering = ["sort_order", "id"]
        constraints = [models.UniqueConstraint(fields=["code"], name="delivery_option_unique_code")]

    def __str__(self):
        return self.name
