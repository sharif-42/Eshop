from catalogs.models import Catalog


class CatalogService:
    model = Catalog

    def get_active_catalog_list(self):
        """Active catalogs, ordered by sort_order then name."""
        return self.model.objects.filter(is_active=True).order_by("sort_order", "name")

    def get_product_catalogs(self, product):
        """Active catalogs the product is linked to, in the same order as the catalog list."""
        return self.get_active_catalog_list().filter(catalog_products__product=product)
