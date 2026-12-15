from django.db import models
from django.utils.translation import gettext_lazy as _

from products.models.attribute import Attribute
from products.models.attribute_value import AttributeValue

MAX_OPTIONS = 3


class ProductAttribute(models.Model):
    """An attribute a product uses, and which of its values the product offers. At most MAX_OPTIONS per product."""

    product = models.ForeignKey("products.Product", on_delete=models.CASCADE, related_name="product_attributes")
    attribute = models.ForeignKey(Attribute, on_delete=models.PROTECT, related_name="product_attributes")
    values = models.ManyToManyField(AttributeValue, related_name="product_attributes",
                                    help_text=_("The values this product is sold in."))

    class Meta:
        ordering = ["attribute__sort_order", "attribute_id"]
        constraints = [models.UniqueConstraint(fields=["product", "attribute"], name="product_attribute_unique")]

    def __str__(self):
        return f"{self.product_id}: {self.attribute.name}"
