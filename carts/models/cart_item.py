from django.core.validators import MinValueValidator
from django.db import models
from django.db.models import Q
from django.utils.translation import gettext_lazy as _

from products.models import Product, ProductVariant


class CartItem(models.Model):
    """One variant of a product in a cart, with its quantity."""
    cart = models.ForeignKey("carts.Cart", on_delete=models.CASCADE, related_name="items")
    variant = models.ForeignKey(ProductVariant, on_delete=models.CASCADE, related_name="cart_items")
    # The variant's product, kept for prices and availability; set from the variant on save.
    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name="cart_items", editable=False)
    quantity = models.PositiveIntegerField(
        validators=[MinValueValidator(1)],
        help_text=_("Number of units; at least 1."),
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at", "id"]
        constraints = [
            models.UniqueConstraint(fields=["cart", "variant"], name="cart_item_unique_variant"),
            models.CheckConstraint(condition=Q(quantity__gte=1), name="cart_item_quantity_gte_1"),
        ]

    def __str__(self):
        return f"{self.cart_id}:{self.variant_id}x{self.quantity}"

    def save(self, *args, **kwargs):
        self.product_id = self.variant.product_id
        super().save(*args, **kwargs)
