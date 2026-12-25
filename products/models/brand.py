from django.db import models
from django.db.models.functions import Lower
from django.utils.translation import gettext_lazy as _

from common.models.base import BaseModel


class Brand(BaseModel):
    """
    Who makes a product (Apple, Samsonite). Kept as its own list so every product of a brand
    spells it the same way and the shop can filter by it. A product has at most one. An inactive
    brand stays on its products but the shop neither shows it nor offers it as a filter.
    """

    name = models.CharField(max_length=100, help_text=_("As the maker writes it, e.g. Apple, Samsonite."))

    class Meta:
        ordering = ["name", "id"]
        constraints = [
            models.UniqueConstraint(fields=["code"], name="brand_unique_code"),
            models.UniqueConstraint(Lower("name"), name="brand_unique_name",
                                    violation_error_message="Another brand already has this name."),
        ]

    def __str__(self):
        return self.name
