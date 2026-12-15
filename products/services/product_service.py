from django.core.cache import cache
from django.db.models import Case, IntegerField, Q, Value, When
from django.utils import timezone

from prices.services import PriceService
from products.constants import ProductOrdering
from products.exceptions import ProductNotFoundException
from products.models import Product


class ProductService:
    model = Product
    price_service_class = PriceService

    # Every order ends with the id, so pages of a paginated list never repeat or skip a product.
    ORDER_BY = {
        ProductOrdering.NEWEST: ("-created_at", "-id"),
        ProductOrdering.PRICE: ("current_price", "-created_at", "-id"),
        ProductOrdering.PRICE_DESC: ("-current_price", "-created_at", "-id"),
        ProductOrdering.NAME: ("name", "id"),
    }

    def get_active_product_list(self, search=None, catalogs=None, min_price=None, max_price=None, ordering=None):
        """
        Products that are active and inside their validity window, each annotated with
        ``current_price`` (a running sale price, else the default price).

        :param search: case-insensitive text matched in name, short description or code
        :param catalogs: catalog codes; keeps products in any of these active catalogs
        :param min_price: lowest current price, inclusive
        :param max_price: highest current price, inclusive
        :param ordering: a ProductOrdering value. Without one: best match first when searching,
            otherwise newest first.
        """
        now = timezone.now()
        products = self.model.objects.filter(
            is_active=True, valid_from__lte=now, valid_until__gte=now
        ).annotate(
            current_price=self.price_service_class().current_price_expression(now),
        ).prefetch_related("images")

        if catalogs:
            # A subquery rather than a join, so a product in two of the catalogs is listed once.
            in_catalogs = self.model.objects.filter(
                catalog_products__catalog__code__in=catalogs, catalog_products__catalog__is_active=True,
            ).values("pk")
            products = products.filter(pk__in=in_catalogs)
        if min_price is not None:
            products = products.filter(current_price__gte=min_price)
        if max_price is not None:
            products = products.filter(current_price__lte=max_price)
        if search:
            products = self._search(products, search)
            if not ordering:
                return products.order_by("match_rank", "-created_at", "-id")
        return products.order_by(*self.ORDER_BY[ordering or ProductOrdering.NEWEST])

    @staticmethod
    def _search(products, term):
        """Keep products matching ``term``, annotated with ``match_rank``: 0 name starts with it, 1 name has it, 2 elsewhere."""
        matches = Q(name__icontains=term) | Q(short_description__icontains=term) | Q(code__icontains=term)
        return products.filter(matches).annotate(
            match_rank=Case(
                When(name__istartswith=term, then=Value(0)),
                When(name__icontains=term, then=Value(1)),
                default=Value(2),
                output_field=IntegerField(),
            ),
        )

    def get_cached_product(self, cache_key):
        cached_response = cache.get(cache_key)
        return cached_response

    def _get_product_by_code(self, code):
        """
        :param code:
        :return:
        """
        try:
            return self.model.objects.get(code=code)
        except Product.DoesNotExist:
            raise ProductNotFoundException(message=f"Product Not Found with code: '{code}'")

    def get_product_by_code(self, code, use_cache=False):
        """
        :param code: Product code
        :param use_cache: If true product will be searched on cache first.
        :return: Product object
        """
        product = None
        cache_key = f"product-{code}"
        if use_cache:
            cached_response = self.get_cached_product(cache_key=cache_key)
            if cached_response:
                product = cached_response
        if not product:
            # product not found in cache.
            product = self._get_product_by_code(code=code)
            # product found, now set the cache to use it later
            cache.set(cache_key, product, 60 * 60)

        return product
