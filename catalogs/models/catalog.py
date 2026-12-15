from django.db import models
from django.utils.translation import gettext_lazy as _

from common.models.base import BaseModel


class Catalog(BaseModel):
    """A flat, ordered group of products, linked through CatalogProduct. The shop uses it as a filter."""

    name = models.CharField(max_length=256, help_text=_("Name of catalog."))
    description = models.TextField(blank=True, default="", help_text=_("Description of catalog."))
    sort_order = models.IntegerField(default=0, help_text=_("Catalogs with lower values come first."))

    class Meta:
        ordering = ["sort_order", "-id"]
        constraints = [
            models.UniqueConstraint(fields=["code"], name="catalog_unique_code"),
        ]

    def __str__(self):
        return f"{self.code}-{self.name}"
