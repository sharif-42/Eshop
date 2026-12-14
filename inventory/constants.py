from django.db import models
from django.utils.translation import gettext_lazy as _


class StockReason(models.TextChoices):
    RESTOCK = "restock", _("Restock")
    ADJUSTMENT = "adjustment", _("Adjustment")
    SALE = "sale", _("Sale")
    CANCELLATION = "cancellation", _("Order cancelled")


# Reasons staff can choose in the admin; sales and cancellations come from orders.
MANUAL_REASONS = (StockReason.RESTOCK, StockReason.ADJUSTMENT)
