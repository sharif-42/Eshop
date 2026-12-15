from django.db import models
from django.utils.translation import gettext_lazy as _


class ProductOrdering(models.TextChoices):
    NEWEST = "newest", _("Newest first")
    PRICE = "price", _("Price: low to high")
    PRICE_DESC = "-price", _("Price: high to low")
    NAME = "name", _("Name")


SEARCH_MAX_LENGTH = 100
