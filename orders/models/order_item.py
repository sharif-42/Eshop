from django.core.validators import MinValueValidator
from django.db import models
from django.db.models import Q
from django.utils.translation import gettext_lazy as _

from products.models import Product, ProductVariant


class OrderItem(models.Model):
    """One line of an order: a product variant, with codes, names and price copied at checkout."""
    order = models.ForeignKey("orders.Order", on_delete=models.CASCADE, related_name="items")
    product = models.ForeignKey(
        Product, on_delete=models.SET_NULL, null=True, related_name="order_items",
        help_text=_("Kept for reporting; the line survives product deletion."),
    )
    variant = models.ForeignKey(
        ProductVariant, on_delete=models.SET_NULL, null=True, related_name="order_items",
        help_text=_("Kept for reporting and stock returns; the line survives variant deletion."),
    )
    product_code = models.CharField(max_length=256)
    product_name = models.CharField(max_length=256)
    variant_code = models.CharField(max_length=128, blank=True, default="")
    variant_name = models.CharField(max_length=255, blank=True, default="", help_text=_('e.g. "M / Red"; empty for a product without options.'))
    unit_price = models.DecimalField(max_digits=12, decimal_places=5, help_text=_("Price at checkout."))
    unit_cost = models.DecimalField(
        max_digits=12, decimal_places=2, null=True, blank=True,
        help_text=_("The product's purchase price at checkout; empty when none was set. Staff only."),
    )
    quantity = models.PositiveIntegerField(validators=[MinValueValidator(1)])
    line_total = models.DecimalField(max_digits=16, decimal_places=5)

    class Meta:
        ordering = ["id"]
        constraints = [
            models.CheckConstraint(condition=Q(quantity__gte=1), name="order_item_quantity_gte_1"),
        ]

    def __str__(self):
        return f"{self.order_id}:{self.product_code}x{self.quantity}"
