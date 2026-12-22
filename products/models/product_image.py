from django.core.exceptions import ValidationError
from django.db import models
from django.utils.translation import gettext_lazy as _

from common.images import shrink_upload
from common.validators import IMAGE_VALIDATORS


def product_image_path(instance, filename):
    """Keep each product's images together: products/<product code>/<file name>."""
    return f"products/{instance.product.code}/{filename}"


class ProductImage(models.Model):
    """One image of a product; the first by sort_order is the product's main image."""

    product = models.ForeignKey("products.Product", on_delete=models.CASCADE, related_name="images")
    image = models.ImageField(upload_to=product_image_path, validators=IMAGE_VALIDATORS,
                              help_text=_("JPG, PNG or WebP, at most 5 MB."))
    alt_text = models.CharField(max_length=255, blank=True, default="",
                                help_text=_("Describes the image for screen readers and search engines."))
    sort_order = models.IntegerField(default=0, help_text=_("Lower values come first; the first is the main image."))
    attribute_value = models.ForeignKey(
        "products.AttributeValue", on_delete=models.SET_NULL, null=True, blank=True, related_name="images",
        help_text=_("Show this image only for that value, e.g. Colour: Red. Empty: every variant."),
    )

    class Meta:
        ordering = ["sort_order", "id"]

    def clean(self):
        super().clean()
        if self.attribute_value_id and self.product_id and not self.attribute_value.product_attributes.filter(
                product_id=self.product_id).exists():
            raise ValidationError({"attribute_value": _("Choose a value this product is sold in.")})

    def __str__(self):
        return f"{self.product_id}:{self.image.name}"

    def save(self, *args, **kwargs):
        if shrunk := shrink_upload(self.image):
            self.image = shrunk
        super().save(*args, **kwargs)
