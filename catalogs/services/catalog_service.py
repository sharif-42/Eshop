from catalogs.models import Catalog, CatalogProduct


class CatalogService:
    model = Catalog

    def get_active_catalog_list(self):
        """Active catalogs, ordered by sort_order then name."""
        return self.model.objects.filter(is_active=True).order_by("sort_order", "name")

    def get_product_catalogs(self, product):
        """Active catalogs the product is linked to, in the same order as the catalog list."""
        return self.get_active_catalog_list().filter(catalog_products__product=product)

    @staticmethod
    def set_product_catalogs(product, catalogs):
        """Put the product in exactly these catalogs (links to other catalogs are removed)."""
        CatalogProduct.objects.filter(product=product).exclude(catalog__in=catalogs).delete()
        linked = set(CatalogProduct.objects.filter(product=product).values_list("catalog_id", flat=True))
        CatalogProduct.objects.bulk_create(
            [CatalogProduct(catalog=catalog, product=product) for catalog in catalogs if catalog.pk not in linked])

    # --- staff edits (dashboard) ---------------------------------------------------------------

    def create_catalog(self, data, user) -> Catalog:
        """Create a catalog from form ``data`` (model fields)."""
        catalog = self.model(**data, created_by=user, updated_by=user)
        catalog.save()
        return catalog

    @staticmethod
    def update_catalog(catalog, data, user) -> Catalog:
        """Change the fields in ``data``; the code is kept, since shop filter links use it."""
        data.pop("code", None)
        for field, value in data.items():
            setattr(catalog, field, value)
        catalog.updated_by = user
        catalog.save()
        return catalog

    @staticmethod
    def add_product(catalog, product) -> bool:
        """Link ``product`` to ``catalog``; False when it was already there."""
        _, created = CatalogProduct.objects.get_or_create(catalog=catalog, product=product)
        return created

    @staticmethod
    def remove_product(catalog, product) -> bool:
        """Unlink ``product`` from ``catalog``; False when it wasn't there."""
        deleted, _ = CatalogProduct.objects.filter(catalog=catalog, product=product).delete()
        return bool(deleted)
