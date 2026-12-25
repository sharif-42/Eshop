from django.core.cache import cache
from django.db.models import Case, Count, Exists, F, IntegerField, Max, Min, OuterRef, Q, Value, When

from common.dates import shop_today
from prices.services import PriceService
from products.constants import ProductOrdering
from products.exceptions import ProductNotFoundException
from inventory.services.stock_service import StockService
from products.models import Attribute, Brand, Product, ProductAttribute, ProductVariant
from rest_utils.fields import product_images_prefetch
from reviews.services import ReviewService
from wishlists.services import WishlistService



def product_cache_key(code) -> str:
    """Cache key of the product instance ``get_product_by_code(use_cache=True)`` stores; cleared on save and delete."""
    return f"product-{code}"

class ProductService:
    model = Product
    price_service_class = PriceService
    review_service_class = ReviewService
    wishlist_service_class = WishlistService

    # Every order ends with the id, so pages of a paginated list never repeat or skip a product.
    ORDER_BY = {
        ProductOrdering.NEWEST: ("-created_at", "-id"),
        ProductOrdering.PRICE: ("current_price", "-created_at", "-id"),
        ProductOrdering.PRICE_DESC: ("-current_price", "-created_at", "-id"),
        ProductOrdering.NAME: ("name", "id"),
        # Highest average first, then more reviews; unrated products last.
        ProductOrdering.RATING: (F("average_rating").desc(nulls_last=True), "-review_count", "-created_at", "-id"),
    }

    def get_active_product_list(
        self, search=None, catalogs=None, min_price=None, max_price=None, options=None, in_stock=False,
        ordering=None, user=None, saved_by=None, brands=None,
    ):
        """
        Products that are active and inside their validity window, each annotated with
        ``current_price`` (a running sale price, else the default price), ``regular_price`` (the
        default price while a lower set price runs, else None), ``average_rating`` and
        ``review_count`` (visible reviews), ``in_wishlist`` (for ``user``; False for guests),
        ``total_stock`` (units of active variants) and ``has_variants`` (has attributes).

        :param search: case-insensitive text matched in name, short description or code
        :param catalogs: catalog codes; keeps products in any of these active catalogs
        :param brands: brand codes; keeps products of any of these active brands
        :param min_price: lowest current price, inclusive
        :param max_price: highest current price, inclusive
        :param options: ``{attribute code: [value codes]}``; keeps products with an active variant
            that has one of the listed values of every listed attribute
        :param in_stock: keep products that can be ordered now (with ``options``: in a matching variant)
        :param ordering: a ProductOrdering value. Without one: best match first when searching,
            otherwise newest first.
        :param user: the requesting user, for ``in_wishlist``
        :param saved_by: keep only this user's saved products, annotated with ``added_at`` and
            ordered last saved first (the wishlist); the other params are ignored
        """
        wishlist = self.wishlist_service_class()
        products = self._active_products().annotate(
            in_wishlist=wishlist.in_wishlist_expression(user),
            total_stock=StockService.total_stock_expression(),
            has_variants=Exists(ProductAttribute.objects.filter(product=OuterRef("pk"))),
            **self.review_service_class().rating_annotations(),
        ).prefetch_related(product_images_prefetch())

        if saved_by is not None:
            return products.annotate(added_at=wishlist.added_at_expression(saved_by)).filter(
                added_at__isnull=False,
            ).order_by("-added_at", "-id")

        products = self._filter(products, catalogs, min_price, max_price, options, in_stock, brands)
        if search:
            products = self._search(products, search)
            if not ordering:
                return products.order_by("match_rank", "-created_at", "-id")
        return products.order_by(*self.ORDER_BY[ordering or ProductOrdering.NEWEST])

    def get_filter_options(self, search=None, catalogs=None, min_price=None, max_price=None, options=None, in_stock=False,
                           brands=None):
        """
        What the product list's filters can narrow to, given the same params as
        ``get_active_product_list``:

        - ``options``: ``[{"attribute": Attribute, "values": [{"value": AttributeValue, "count", "selected"}]}]``.
          ``count`` is how many products of the list, filtered by everything except this
          attribute's own picks, have a matching active variant with the value. Values with no
          products are left out unless picked; attributes with no values left are left out.
        - ``brands``: ``[{"brand": Brand, "count", "selected"}]``, active brands by name. ``count``
          is how many products of the list, filtered by everything except the brands, have it.
          Brands with no products are left out unless picked.
        - ``price``: ``{"min", "max"}`` current price over the list filtered by everything except
          the price range; None when nothing matches.
        """
        options = options or {}
        brands = brands or []
        products = self._active_products()
        if search:
            products = self._search(products, search)
        # Options and stock are matched per variant in the counts, so only the product-level filters here.
        listed = self._filter(products, catalogs, min_price, max_price, brands=brands).values("pk")
        counts = self._value_counts(listed, options, in_stock)

        groups = []
        for attribute in Attribute.objects.prefetch_related("values"):
            picked = options.get(attribute.code, [])
            values = [
                {"value": value, "count": counts.get(value.pk, 0), "selected": value.code in picked}
                for value in attribute.values.all()
                if counts.get(value.pk) or value.code in picked
            ]
            if values:
                groups.append({"attribute": attribute, "values": values})

        prices = self._filter(products, catalogs, options=options, in_stock=in_stock, brands=brands).aggregate(
            min=Min("current_price"), max=Max("current_price"),
        )
        return {
            "options": groups,
            "brands": self._brand_counts(self._filter(products, catalogs, min_price, max_price, options, in_stock), brands),
            "price": prices if prices["min"] is not None else None,
        }

    def _brand_counts(self, products, picked):
        """The brands filter: active brands with how many of ``products`` each has, plus any picked one."""
        counts = dict(self.model.objects.filter(pk__in=products.values("pk")).values_list("brand").annotate(n=Count("pk")))
        return [
            {"brand": brand, "count": counts.get(brand.pk, 0), "selected": brand.code in picked}
            for brand in Brand.objects.filter(is_active=True)
            if counts.get(brand.pk) or brand.code in picked
        ]

    @staticmethod
    def get_shop_brand(product):
        """The product's brand as the shop shows it, read fresh: None without one or when it's turned off."""
        if product.brand_id is None:
            return None
        return Brand.objects.filter(pk=product.brand_id, is_active=True).first()

    @staticmethod
    def on_sale_q(day) -> Q:
        """The products the shop shows on ``day``: active and inside their validity window (both days included)."""
        return Q(is_active=True, valid_from__lte=day, valid_until__gte=day)

    def _active_products(self):
        """
        Active products inside their validity window, annotated with ``current_price`` and
        ``regular_price`` (the default price when a lower set price is running, else NULL).
        """
        today = shop_today()
        prices = self.price_service_class()
        return self.model.objects.filter(self.on_sale_q(today)).select_related("brand").annotate(
            current_price=prices.current_price_expression(today),
        ).annotate(regular_price=prices.regular_price_expression())

    def _filter(self, products, catalogs=None, min_price=None, max_price=None, options=None, in_stock=False,
                brands=None):
        if brands:
            products = products.filter(brand__code__in=brands, brand__is_active=True)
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
        if options or in_stock:
            products = products.filter(Exists(self._matching_variants(options, in_stock).filter(product=OuterRef("pk"))))
        return products

    @staticmethod
    def _matching_variants(options=None, in_stock=False, skip=None):
        """
        Active variants with one of the picked values of every picked attribute (but ``skip``),
        and orderable when ``in_stock``. One ``filter()`` per attribute gives each its own join, so
        every attribute is matched on the same variant.
        """
        variants = ProductVariant.objects.filter(is_active=True)
        for code, values in (options or {}).items():
            if code != skip:
                variants = variants.filter(attribute_values__attribute__code=code, attribute_values__code__in=values)
        if in_stock:
            variants = variants.filter(StockService.orderable_variant_q())
        return variants

    def _value_counts(self, listed, options, in_stock):
        """
        ``{attribute value pk: products}`` for ``get_filter_options``: one query for the attributes
        nobody picked (all picks apply), plus one per picked attribute (the other picks apply).
        """
        through = ProductVariant.attribute_values.through

        def count(variants, values):
            rows = through.objects.filter(values, productvariant__in=variants.filter(product__in=listed))
            return dict(rows.values_list("attributevalue").annotate(products=Count("productvariant__product", distinct=True)))

        counts = count(self._matching_variants(options, in_stock), ~Q(attributevalue__attribute__code__in=list(options)))
        for code in options:
            counts.update(count(self._matching_variants(options, in_stock, skip=code), Q(attributevalue__attribute__code=code)))
        return counts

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
        cache_key = product_cache_key(code)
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
