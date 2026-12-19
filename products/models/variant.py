from django.db import models
from django.db.models import Q
from django.utils.translation import gettext_lazy as _

from common.models.base import BaseModel
from products.models.attribute_value import AttributeValue

MAX_VARIANTS = 100


class ProductVariant(BaseModel):
    """
    What the customer actually buys: a product with one value per attribute it uses ("M / Red").
    A product without attributes has a single default variant whose code is the product's code. Stock is kept
    per variant and changed only through inventory.services.StockService. Variants are
    deactivated, never deleted, once orders or stock movements point at them.
    """

    product = models.ForeignKey("products.Product", on_delete=models.CASCADE, related_name="variants")
    attribute_values = models.ManyToManyField(AttributeValue, blank=True, related_name="variants")
    is_default = models.BooleanField(
        default=False, editable=False,
        help_text=_("The variant of a product without attributes; it has no attribute values."),
    )
    name = models.CharField(max_length=255, blank=True, default="", editable=False,
                            help_text=_('The attribute values in order, e.g. "M / Red"; empty for the default variant.'))
    # Changed only through inventory.services.StockService, which logs every change.
    stock = models.IntegerField(
        default=0, help_text=_("Units in stock. Below 0 only for pre-order products: units owed."),
    )
    sort_order = models.IntegerField(default=0, help_text=_("Lower values come first."))
    off_by_staff = models.BooleanField(
        default=False, editable=False,
        help_text=_("Staff turned this variant off. Variants the sync turned off (a value no longer offered) "
                    "come back on when their values are offered again; these stay off."),
    )

    class Meta:
        ordering = ["sort_order", "id"]
        constraints = [
            models.UniqueConstraint(fields=["code"], name="product_variant_unique_code"),
            models.UniqueConstraint(fields=["product"], condition=Q(is_default=True),
                                    name="product_variant_one_default"),
        ]

    def __str__(self):
        return f"{self.code} ({self.name})" if self.name else self.code
