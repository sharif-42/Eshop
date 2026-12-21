from uuid import uuid4

from django.conf import settings
from django.db import models
from django.utils.translation import gettext_lazy as _

from orders.constants import OrderStatus, PaymentMethod, PaymentStatus


class Order(models.Model):
    uuid = models.UUIDField(default=uuid4, unique=True, editable=False, help_text=_("Public identifier."))
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True, related_name="orders",
        help_text=_("Empty for a guest order, which has only the recipient name and phone number."),
    )
    status = models.CharField(max_length=16, choices=OrderStatus.choices, default=OrderStatus.PENDING)
    note = models.TextField(blank=True, default="", help_text=_("Note from the customer."))
    subtotal = models.DecimalField(max_digits=16, decimal_places=5, default=0, help_text=_("Sum of line totals."))
    delivery_charge = models.DecimalField(max_digits=12, decimal_places=5, default=0)
    total = models.DecimalField(max_digits=16, decimal_places=5, help_text=_("Subtotal plus delivery charge."))

    # Delivery option, copied at checkout; blank on orders placed before options existed.
    delivery_option_code = models.CharField(max_length=128, blank=True, default="")
    delivery_option_name = models.CharField(max_length=64, blank=True, default="")

    payment_method = models.CharField(
        max_length=32, choices=PaymentMethod.choices, default=PaymentMethod.CASH_ON_DELIVERY,
    )
    payment_status = models.CharField(max_length=16, choices=PaymentStatus.choices, default=PaymentStatus.UNPAID)
    paid_at = models.DateTimeField(null=True, blank=True)

    # Delivery address, copied at checkout so later changes to the saved address or the
    # locations don't touch the order. Blank on orders placed before addresses existed.
    recipient_name = models.CharField(max_length=255, blank=True, default="")
    phone_number = models.CharField(max_length=14, blank=True, default="")
    address_line = models.CharField(max_length=512, blank=True, default="")
    postcode = models.CharField(max_length=4, blank=True, default="")
    area_name = models.CharField(max_length=64, blank=True, default="")
    area_bn_name = models.CharField(max_length=64, blank=True, default="")
    district_name = models.CharField(max_length=64, blank=True, default="")
    district_bn_name = models.CharField(max_length=64, blank=True, default="")
    division_name = models.CharField(max_length=64, blank=True, default="")
    division_bn_name = models.CharField(max_length=64, blank=True, default="")

    # Set by staff when shipping or cancelling; shown to the customer.
    courier_name = models.CharField(max_length=64, blank=True, default="")
    tracking_number = models.CharField(max_length=64, blank=True, default="")
    cancellation_reason = models.CharField(max_length=255, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        indexes = [models.Index(fields=["user", "-created_at"])]

    def __str__(self):
        return str(self.uuid)

    @property
    def is_guest(self) -> bool:
        """Placed without an account (guest checkout)."""
        return self.user_id is None
