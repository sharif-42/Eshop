from decimal import Decimal

from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models
from django.utils.translation import gettext_lazy as _

from common.models.base import LogBase


class DeliverySettings(LogBase):
    """The shop's delivery settings: a single row, edited in the admin, which records who changed it."""

    charge = models.DecimalField(
        max_digits=12, decimal_places=5, default=Decimal("0"), validators=[MinValueValidator(Decimal("0"))],
        help_text=_("Flat delivery charge added to every order, in BDT. Orders keep the charge they were placed with."),
    )
    # SET_NULL, not LogBase's CASCADE: deleting a staff user mustn't delete the settings (and reset the charge).
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="+",
    )
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="+",
    )

    class Meta:
        verbose_name = verbose_name_plural = "delivery settings"

    def __str__(self):
        return "Delivery settings"

    @classmethod
    def load(cls):
        """The single row, created with defaults if it's missing."""
        settings, _ = cls.objects.get_or_create(pk=1)
        return settings
