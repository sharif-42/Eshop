from uuid import uuid4

from django.conf import settings
from django.db import models
from django.utils.translation import gettext_lazy as _


class Cart(models.Model):
    """
    A shopping cart. With ``user`` set it is that user's cart; without, it is a guest cart
    found by ``token`` (sent by the client in the ``X-Cart-Token`` header).
    """
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.CASCADE,
        related_name="cart",
        help_text=_("Owner of the cart. Empty for a guest cart."),
    )
    token = models.UUIDField(
        default=uuid4,
        unique=True,
        editable=False,
        help_text=_("Identifies a guest cart. Ignored once the cart belongs to a user."),
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True, help_text=_("Last change; guest carts expire from here."))

    class Meta:
        indexes = [models.Index(fields=["updated_at"])]

    def __str__(self):
        owner = self.user_id or "guest"
        return f"Cart {self.pk} ({owner})"
