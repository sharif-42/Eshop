from django.core.validators import MinValueValidator
from django.db import models
from django.db.models import Q
from django.utils.translation import gettext_lazy as _

from products.models import Product


class OrderItem(models.Model):
    """One product line of an order, with code, name and price copied at checkout."""
    order = models.ForeignKey("orders.Order", on_delete=models.CASCADE, related_name="items")
    product = models.ForeignKey(
        Product, on_delete=models.SET_NULL, null=True, related_name="order_items",
        help_text=_("Kept for reporting; the line survives product deletion."),
    )
    product_code = models.CharField(max_length=256)
    product_name = models.CharField(max_length=256)
    unit_price = models.DecimalField(max_digits=12, decimal_places=5, help_text=_("Price at checkout."))
    quantity = models.PositiveIntegerField(validators=[MinValueValidator(1)])
    line_total = models.DecimalField(max_digits=16, decimal_places=5)

    class Meta:
        ordering = ["id"]
        constraints = [
            models.CheckConstraint(condition=Q(quantity__gte=1), name="order_item_quantity_gte_1"),
        ]

    def __str__(self):
        return f"{self.order_id}:{self.product_code}x{self.quantity}"
