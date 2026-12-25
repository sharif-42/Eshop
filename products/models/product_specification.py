from django.db import models
from django.utils.translation import gettext_lazy as _

# Rows a product may have: a full phone spec sheet fits; more would be a page, not a table.
MAX_SPECIFICATIONS = 60


class ProductSpecification(models.Model):
    """
    One line of a product's spec sheet, e.g. Material: Full-grain leather. Facts to read, not
    choices: what a shopper picks (Size, Colour) is an attribute. Rows with the same ``group``
    (Display, Battery) are shown under that heading; without one they form a single table.
    """

    product = models.ForeignKey(
        "products.Product",
        on_delete=models.CASCADE,
        related_name="specifications"
    )
    group = models.CharField(
        max_length=50,
        blank=True,
        default="",
        help_text=_("Optional heading, e.g. Display or Battery. Rows with the same one go together.")
    )
    name = models.CharField(max_length=60, help_text=_("e.g. Material, Dimensions, Weight."))
    value = models.CharField(max_length=255, help_text=_("e.g. Full-grain leather, 38 × 28 × 14 cm."))
    sort_order = models.IntegerField(default=0, help_text=_("Lower values come first."))

    class Meta:
        ordering = ["sort_order", "id"]

    def __str__(self):
        return f"{self.product_id}:{self.name}"
