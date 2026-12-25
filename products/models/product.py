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
    valid_from = models.DateField(
        null=True,
        blank=True,
        verbose_name=_("Valid from"),
        help_text=_("First day the product is on sale (the shop's day, SHOP_TIME_ZONE)."),
    )
    valid_until = models.DateField(
        null=True,
        blank=True,
        verbose_name=_("Valid until"),
        help_text=_("Last day the product is on sale (inclusive)."),
    )
    default_price = models.DecimalField(
        max_digits=12,
        decimal_places=5,
        validators=[MinValueValidator(Decimal("0"))],
        help_text=_("Price used when no active Price covers the current time."),
    )
    purchase_price = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        null=True,
        blank=True,
        validators=[MinValueValidator(Decimal("0"))],
        help_text=_("What the shop pays for one unit; staff only, never shown in the shop. "
                    "Copied into order lines at checkout to work out the profit."),
    )
    pre_order = models.BooleanField(
        default=False,
        verbose_name=_("Product is a pre-order product"),
        help_text=_('Can be pre ordered')
    )
    brand = models.ForeignKey(
        "products.Brand",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="products",
        help_text=_("Who makes it. Optional; a brand with products can't be deleted, only turned off."),
    )
    track_stock = models.BooleanField(
        default=True,
        help_text=_("Off: unlimited, never out of stock (e.g. a service). Applies to every variant."),
    )

    class Meta:
        indexes = [
            models.Index(fields=["code",]),
            models.Index(fields=["code", "is_active"]),
        ]

    def __str__(self):
        return f"{self.code}-{self.name}"

    def save(self, *args, **kwargs):
        super().save(*args, **kwargs)
        self._sync_default_variant()

    def _sync_default_variant(self):
        """Every product has a default variant, coded like the product (used while it has no attributes)."""
        from products.models.variant import ProductVariant
        default = ProductVariant.objects.filter(product=self, is_default=True).first()
        if default is None:
            ProductVariant.objects.create(product=self, is_default=True, code=self.code,
                                          is_active=not self.product_attributes.exists())
        elif default.code != self.code:
            ProductVariant.objects.filter(pk=default.pk).update(code=self.code)
