from django.db import models
from django.utils.translation import gettext_lazy as _

from products.models import Product


class CatalogProduct(models.Model):
    """Links a product to a catalog, with the product's sort order in that catalog."""

    catalog = models.ForeignKey(
        "catalogs.Catalog",
        on_delete=models.CASCADE,
        related_name="catalog_products",
    )
    product = models.ForeignKey(
        Product,
        on_delete=models.CASCADE,
        related_name="catalog_products",
    )
    sort_order = models.IntegerField(default=0, help_text=_("Products with lower values come first."))

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["catalog", "product"], name="catalog_product_unique_link"),
        ]

    def __str__(self):
        return f"{self.catalog_id}:{self.product_id}@{self.sort_order}"
