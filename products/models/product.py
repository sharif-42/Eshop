from decimal import Decimal

from django.core.validators import MinValueValidator
from django.db import models
from django.utils.translation import gettext_lazy as _

from common.models.base import BaseModel


class Product(BaseModel):
    name = models.CharField(max_length=256, help_text=_("Name of product."))
    short_description = models.TextField(
        help_text=_("Short summary, can be used in search results."),
        blank=True,
        default="",
    )
    long_description = models.TextField(
        help_text=_("Long Description"), blank=True, default=""
    )
    valid_from = models.DateTimeField(
        null=True,
        blank=True,
        verbose_name=_("Valid from"),
        help_text=_("Enter the datetime from which the product is valid"),
    )
    valid_until = models.DateTimeField(
        null=True,
        blank=True,
        verbose_name=_("Valid until"),
        help_text=_("Enter the datetime on which the product's validity expires"),
    )
    default_price = models.DecimalField(
        max_digits=12,
        decimal_places=5,
        validators=[MinValueValidator(Decimal("0"))],
        help_text=_("Price used when no active Price covers the current time."),
    )
    pre_order = models.BooleanField(
        default=False,
        verbose_name=_("Product is a pre-order product"),
        help_text=_('Can be pre ordered')
    )
    track_stock = models.BooleanField(
        default=True,
        help_text=_("Off: unlimited, never out of stock (e.g. a service)."),
    )
    # Changed only through inventory.services.StockService, which logs every change.
    stock = models.IntegerField(
        default=0,
        help_text=_("Units in stock. Below 0 only for pre-order products: units owed."),
    )

    class Meta:
        indexes = [
            models.Index(fields=["code",]),
            models.Index(fields=["code", "is_active"]),
        ]

    def __str__(self):
        return f"{self.code}-{self.name}"
