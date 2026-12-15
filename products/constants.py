from django.db import models
from django.utils.translation import gettext_lazy as _


class ProductOrdering(models.TextChoices):
    NEWEST = "newest", _("Newest first")
    PRICE = "price", _("Price: low to high")
    PRICE_DESC = "-price", _("Price: high to low")
    NAME = "name", _("Name")
    RATING = "rating", _("Top rated")


SEARCH_MAX_LENGTH = 100

# Bounds of the ?options= filter, so a hand-made URL can't build a huge query.
MAX_FILTER_ATTRIBUTES = 10
MAX_FILTER_VALUES = 20
