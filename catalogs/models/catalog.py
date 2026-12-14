from django.db import models
from django.utils.translation import gettext_lazy as _

from common.models.base import BaseModel
from common.validators import IMAGE_VALIDATORS


class Catalog(BaseModel):
    """A flat, ordered group of products, linked through CatalogProduct."""

    name = models.CharField(max_length=256, help_text=_("Name of catalog."))
    description = models.TextField(blank=True, default="", help_text=_("Description of catalog."))
    sort_order = models.IntegerField(default=0, help_text=_("Catalogs with lower values come first."))
    title = models.CharField(max_length=256, blank=True, default="", help_text=_("Banner headline."))
    short_description = models.CharField(
        max_length=512, blank=True, default="", help_text=_("Short text shown under the title."),
    )
    banner_image = models.ImageField(
        upload_to="catalogs/", blank=True, validators=IMAGE_VALIDATORS,
        help_text=_("JPG, PNG or WebP, at most 5 MB."),
    )

    class Meta:
        ordering = ["sort_order", "-id"]
        constraints = [
            models.UniqueConstraint(fields=["code"], name="catalog_unique_code"),
        ]

    def __str__(self):
        return f"{self.code}-{self.name}"
