from django.core.validators import MinValueValidator
from django.db import models
from django.utils.translation import gettext_lazy as _

from common.models.base import LogBase


class StockSettings(LogBase):
    """Shop-wide stock settings: a single row, edited in the admin."""

    low_stock_threshold = models.PositiveIntegerField(
        default=5, validators=[MinValueValidator(1)],
        help_text=_("At or below this many units, shoppers see how many are left."),
    )

    class Meta:
        verbose_name = verbose_name_plural = "stock settings"

    def __str__(self):
        return "Stock settings"

    @classmethod
    def load(cls):
        """The single row, created with defaults if it's missing."""
        settings, _ = cls.objects.get_or_create(pk=1)
        return settings
