from decimal import Decimal

from django.contrib.postgres.constraints import ExclusionConstraint
from django.contrib.postgres.fields import DateRangeField, DateTimeRangeField, RangeBoundary, RangeOperators
from django.core.validators import MinValueValidator
from django.db import models
from django.db.models import F, Func, Q
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from common.models.base import BaseModel
from prices.validators import PriceValidator
from products.models import Product


class TsTzRange(Func):
    """The old timestamp windows; migration 0001 imports it."""

    function = "TSTZRANGE"
    output_field = DateTimeRangeField()


class DateRange(Func):
    function = "DATERANGE"
    output_field = DateRangeField()


class Price(BaseModel):
    """
    A product's price from ``valid_from`` to ``valid_until``, both days included (the shop's days,
    SHOP_TIME_ZONE).

    At most one active price of a product may cover any day.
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
    valid_from = models.DateField(
        verbose_name=_("Valid from"),
        help_text=_("First day of the price (inclusive)."),
    )
    valid_until = models.DateField(
        verbose_name=_("Valid until"),
        help_text=_("Last day of the price (inclusive)."),
    )
    deactivated_at = models.DateTimeField(
        null=True, blank=True, editable=False,
        help_text=_("When the price was turned off; set and cleared with is_active."),
    )
    replaced_by = models.ForeignKey(
        "self", null=True, blank=True, on_delete=models.SET_NULL, related_name="replaced",
        help_text=_("The price added in its place, when it was turned off to change it."),
    )
    planned_until = models.DateField(
        null=True, blank=True, editable=False,
        help_text=_("The last day first set, when a newer price later cut this one short."),
    )
    cut_by = models.ForeignKey(
        "self", null=True, blank=True, on_delete=models.SET_NULL, related_name="cut_short",
        help_text=_("The newer price that took over this price's later days."),
    )
    cut_at = models.DateTimeField(null=True, blank=True, editable=False)
    continues = models.ForeignKey(
        "self", null=True, blank=True, on_delete=models.SET_NULL, related_name="continued_by",
        help_text=_("The price this one is the rest of, after a newer price took some of its days."),
    )

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=Q(valid_until__gte=F("valid_from")),
                name="price_valid_until_not_before_valid_from",
            ),
            ExclusionConstraint(
                name="price_no_overlapping_active_windows",
                expressions=[
                    ("product", RangeOperators.EQUAL),
                    (
                        DateRange("valid_from", "valid_until", RangeBoundary(inclusive_upper=True)),
                        RangeOperators.OVERLAPS,
                    ),
                ],
                condition=Q(is_active=True),
            ),
        ]

    def __str__(self):
        return f"{self.product.code}: {self.amount} [{self.valid_from} – {self.valid_until}]"

    def save(self, *args, **kwargs):
        # Keep a record of when it stopped: prices are turned off, never deleted or changed.
        if self.is_active:
            self.deactivated_at = None
        elif self.deactivated_at is None:
            self.deactivated_at = timezone.now()
        super().save(*args, **kwargs)

    def validate_constraints(self, exclude=None):
        # PriceValidator already reports these rules with clear, field-level messages.
        # The DB constraints remain as a backstop for writes that bypass save()
        # (bulk_create, update()) and for concurrent saves.
        pass
