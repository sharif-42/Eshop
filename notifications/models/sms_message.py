from django.db import models
from django.utils.translation import gettext_lazy as _


class SmsKind(models.TextChoices):
    PASSWORD_RESET = "password_reset", _("Password reset code")
    ORDER_PLACED = "order_placed", _("Order placed")
    ORDER_CONFIRMED = "order_confirmed", _("Order confirmed")
    ORDER_SHIPPED = "order_shipped", _("Order shipped")
    ORDER_DELIVERED = "order_delivered", _("Order delivered")
    ORDER_CANCELLED = "order_cancelled", _("Order cancelled")


class SmsStatus(models.TextChoices):
    SENT = "sent", _("Sent")
    FAILED = "failed", _("Failed")


class SmsMessage(models.Model):
    """Every SMS the shop tried to send. Secret parts (reset codes) are masked in ``text``."""

    phone_number = models.CharField(max_length=14)
    kind = models.CharField(max_length=32, choices=SmsKind.choices)
    text = models.TextField()
    status = models.CharField(max_length=8, choices=SmsStatus.choices)
    error = models.CharField(max_length=255, blank=True, default="")
    provider_message_id = models.CharField(max_length=128, blank=True, default="")
    order = models.ForeignKey(
        "orders.Order", on_delete=models.SET_NULL, null=True, blank=True, related_name="sms_messages",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-id"]

    def __str__(self):
        return f"{self.kind} to {self.phone_number} ({self.status})"
