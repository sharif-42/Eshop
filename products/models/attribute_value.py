from django.core.validators import RegexValidator
from django.db import models
from django.utils.translation import gettext_lazy as _

from products.models.attribute import Attribute

hex_colour = RegexValidator(r"^#[0-9A-Fa-f]{6}$", _("Enter a colour like #E53935."))


class AttributeValue(models.Model):
    """One value of an attribute, e.g. M or Red, shared by every product that offers it."""

    attribute = models.ForeignKey(Attribute, on_delete=models.CASCADE, related_name="values")
    value = models.CharField(max_length=50)
    swatch = models.CharField(max_length=7, blank=True, default="", validators=[hex_colour],
                              help_text=_("Optional colour shown as a swatch, e.g. #E53935."))
    sort_order = models.IntegerField(default=0, help_text=_("Order of values on every product (S before M)."))

    class Meta:
        ordering = ["attribute__sort_order", "attribute_id", "sort_order", "id"]
        constraints = [models.UniqueConstraint(fields=["attribute", "value"], name="attribute_value_unique")]

    def __str__(self):
        return f"{self.attribute.name}: {self.value}"
