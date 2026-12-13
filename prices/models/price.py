from decimal import Decimal

from django.contrib.postgres.constraints import ExclusionConstraint
from django.contrib.postgres.fields import DateTimeRangeField, RangeBoundary, RangeOperators
from django.core.validators import MinValueValidator
from django.db import models
from django.db.models import F, Func, Q
from django.utils.translation import gettext_lazy as _

from common.models.base import BaseModel
from prices.validators import PriceValidator
from products.models import Product


class TsTzRange(Func):
    function = "TSTZRANGE"
    output_field = DateTimeRangeField()


class Price(BaseModel):
    """
    A product's price for the half-open window [valid_from, valid_until).

    At most one active price of a product may cover any instant.
    """

    validators = [PriceValidator]

    product = models.ForeignKey(
        Product,
        on_delete=models.CASCADE,
        related_name="prices",
        help_text=_("Product this price belongs to."),
    )
    amount = models.DecimalField(
        max_digits=12,
        decimal_places=5,
        validators=[MinValueValidator(Decimal("0.00001"))],
        help_text=_("Price amount; must be greater than zero."),
    )
    valid_from = models.DateTimeField(
        verbose_name=_("Valid from"),
        help_text=_("Start of the validity window (inclusive)."),
    )
    valid_until = models.DateTimeField(
        verbose_name=_("Valid until"),
        help_text=_("End of the validity window (exclusive)."),
    )

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=Q(valid_until__gt=F("valid_from")),
                name="price_valid_until_after_valid_from",
            ),
            ExclusionConstraint(
                name="price_no_overlapping_active_windows",
                expressions=[
                    ("product", RangeOperators.EQUAL),
                    (
                        TsTzRange("valid_from", "valid_until", RangeBoundary()),
                        RangeOperators.OVERLAPS,
                    ),
                ],
                condition=Q(is_active=True),
            ),
        ]

    def __str__(self):
        return f"{self.product.code}: {self.amount} [{self.valid_from} – {self.valid_until})"

    def validate_constraints(self, exclude=None):
        # PriceValidator already reports these rules with clear, field-level messages.
        # The DB constraints remain as a backstop for writes that bypass save()
        # (bulk_create, update()) and for concurrent saves.
        pass
