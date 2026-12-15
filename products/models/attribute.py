from django.db import models
from django.utils.translation import gettext_lazy as _


class Attribute(models.Model):
    """
    A shop-wide choice customers make, e.g. "Size", "Colour" or "Storage". Defined once; each
    product picks the attributes it uses (ProductAttribute). Use separate attributes for different
    value sets ("Clothing size", "Shoe size"); customers see the name.
    """

    name = models.CharField(max_length=50, unique=True)
    sort_order = models.IntegerField(default=0, help_text=_("Order of attributes on every product (Size before Colour)."))

    class Meta:
        ordering = ["sort_order", "id"]

    def __str__(self):
        return self.name
