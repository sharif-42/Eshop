from django.utils import timezone

from catalogs.exceptions import CatalogNotFoundException
from catalogs.models import Catalog
from products.models import Product


class CatalogService:
    model = Catalog

    def get_active_catalog_list(self):
        """Active catalogs, ordered by sort_order then name."""
        return self.model.objects.filter(is_active=True).order_by("sort_order", "name")

    def get_catalog_by_code(self, code):
        """The active catalog with this code; raises CatalogNotFoundException otherwise."""
        try:
            return self.model.objects.get(code=code, is_active=True)
        except Catalog.DoesNotExist:
            raise CatalogNotFoundException(message=f"Catalog Not Found with code: '{code}'")

    def get_product_catalogs(self, product):
        """Active catalogs the product is linked to, in the same order as the catalog list."""
        return self.get_active_catalog_list().filter(catalog_products__product=product)

    def get_catalog_products(self, catalog):
        """
        Visible products of the catalog, ordered by their sort_order in it, then name.

        A product is visible when it is active and inside its validity window
        (same rule as ProductService.get_active_product_list).
        """
        now = timezone.now()
        # order_by reuses the catalog_products join from filter(), and the unique
        # (catalog, product) link keeps rows distinct.
        return Product.objects.filter(
            catalog_products__catalog=catalog,
            is_active=True,
            valid_from__lte=now,
            valid_until__gte=now,
        ).order_by("catalog_products__sort_order", "name").prefetch_related("images")
