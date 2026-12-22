from django.db import models
from django.utils.translation import gettext_lazy as _

from common.images import shrink_upload
from common.validators import IMAGE_VALIDATORS


def catalog_image_path(instance, filename):
    """Keep each catalog's images together: catalogs/<catalog code>/<file name>."""
    return f"catalogs/{instance.catalog.code}/{filename}"


class CatalogImage(models.Model):
    """One image of a catalog (banner or showcase picture), shown in sort_order."""

    catalog = models.ForeignKey("catalogs.Catalog", on_delete=models.CASCADE, related_name="images")
    image = models.ImageField(upload_to=catalog_image_path, validators=IMAGE_VALIDATORS,
                              help_text=_("JPG, PNG or WebP, at most 5 MB."))
    alt_text = models.CharField(max_length=255, blank=True, default="",
                                help_text=_("Describes the image for screen readers and search engines."))
    sort_order = models.IntegerField(default=0, help_text=_("Lower values come first."))

    class Meta:
        ordering = ["sort_order", "id"]

    def __str__(self):
        return f"{self.catalog_id}:{self.image.name}"

    def save(self, *args, **kwargs):
        if shrunk := shrink_upload(self.image):
            self.image = shrunk
        super().save(*args, **kwargs)
