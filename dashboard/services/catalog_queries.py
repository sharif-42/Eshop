from django.core.paginator import Paginator
from django.db.models import Count, Q

from catalogs.models import Catalog, CatalogImage
from common.dates import shop_today
from dashboard.services.product_queries import ProductStatus
from products.models import Product
from rest_utils.fields import product_images_prefetch

PAGE_SIZE = 20


class CatalogQueries:
    """What the dashboard reads about catalogs: the list, one catalog's products and its images."""

    model = Catalog

    def list_catalogs(self, search="", page=1):
        """A page of catalogs, inactive ones included, each annotated with ``product_count``."""
        catalogs = self.model.objects.annotate(product_count=Count("catalog_products"))
        if search:
            catalogs = catalogs.filter(Q(name__icontains=search) | Q(code__icontains=search))
        return Paginator(catalogs.order_by("sort_order", "name", "id"), PAGE_SIZE).get_page(page)

    def find_catalog(self, code) -> Catalog | None:
        return self.model.objects.select_related("created_by", "updated_by").filter(code=code).first()

    @staticmethod
    def product_counts(catalog) -> dict:
        """``total`` products in the catalog and how many of them are ``on_sale`` today."""
        return Product.objects.filter(catalog_products__catalog=catalog).aggregate(
            total=Count("pk"), on_sale=Count("pk", filter=ProductStatus.q(ProductStatus.ACTIVE, shop_today())))

    @staticmethod
    def products(catalog):
        """The catalog's products by name, inactive ones included."""
        return list(Product.objects.filter(catalog_products__catalog=catalog)
                    .prefetch_related(product_images_prefetch()).order_by("name", "id"))

    @staticmethod
    def products_to_add(catalog, search, limit=8):
        """Up to ``limit`` products matching ``search`` (name or code) that aren't in the catalog yet."""
        if not search:
            return []
        return list(Product.objects.filter(Q(name__icontains=search) | Q(code__icontains=search))
                    .exclude(catalog_products__catalog=catalog)
                    .prefetch_related(product_images_prefetch()).order_by("name", "id")[:limit])

    @staticmethod
    def images(catalog):
        return list(CatalogImage.objects.filter(catalog=catalog))

    @staticmethod
    def find_image(catalog, image_id) -> CatalogImage | None:
        return CatalogImage.objects.filter(catalog=catalog, pk=image_id).first()

    @staticmethod
    def find_product(code) -> Product | None:
        return Product.objects.filter(code=code).first()
