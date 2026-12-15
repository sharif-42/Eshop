from django.conf import settings
from django.db import models


class WishlistItem(models.Model):
    """A product a logged-in user saved for later."""

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="wishlist_items")
    product = models.ForeignKey("products.Product", on_delete=models.CASCADE, related_name="wishlist_items")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        constraints = [
            models.UniqueConstraint(fields=["user", "product"], name="wishlist_item_unique_user_product"),
        ]

    def __str__(self):
        return f"{self.user_id}:{self.product_id}"
