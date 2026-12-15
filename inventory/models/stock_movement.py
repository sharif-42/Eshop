from django.conf import settings
from django.db import models
from django.utils.translation import gettext_lazy as _

from inventory.constants import StockReason


class StockMovement(models.Model):
    """One change to a variant's stock. Written by StockService only; never edited or deleted."""

    variant = models.ForeignKey("products.ProductVariant", on_delete=models.CASCADE, related_name="stock_movements")
    # The variant's product, so the product page can list its whole history.
    product = models.ForeignKey("products.Product", on_delete=models.CASCADE, related_name="stock_movements")
    change = models.IntegerField(help_text=_("Units added (positive) or removed (negative)."))
    stock_after = models.IntegerField(help_text=_("The variant's stock after this change."))
    reason = models.CharField(max_length=16, choices=StockReason.choices)
    order = models.ForeignKey(
        "orders.Order", on_delete=models.PROTECT, null=True, blank=True, related_name="stock_movements",
    )
    note = models.CharField(max_length=255, blank=True, default="")
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="+",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        indexes = [models.Index(fields=["order", "variant"])]

    def __str__(self):
        return f"{self.variant_id} {self.change:+d} ({self.reason})"
