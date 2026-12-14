from django.conf import settings
from django.db import models
from django.utils.translation import gettext_lazy as _

from orders.constants import OrderStatus


class OrderStatusChange(models.Model):
    """A status an order reached, including the first `pending`. Written by OrderService only; never edited."""

    order = models.ForeignKey("orders.Order", on_delete=models.CASCADE, related_name="status_changes")
    status = models.CharField(max_length=16, choices=OrderStatus.choices, help_text=_("The status the order moved to."))
    note = models.CharField(max_length=255, blank=True, default="")
    changed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="+",
        help_text=_("Empty for changes made before history was kept."),
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at", "id"]

    def __str__(self):
        return f"{self.order_id} → {self.status}"
