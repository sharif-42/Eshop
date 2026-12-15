from django.db import models

from products.models import Product


class CatalogProduct(models.Model):
    """Links a product to a catalog."""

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

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["catalog", "product"], name="catalog_product_unique_link"),
        ]

    def __str__(self):
        return f"{self.catalog_id}:{self.product_id}"
