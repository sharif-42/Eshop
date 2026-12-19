from django.core.paginator import Paginator
from datetime import timedelta

from django.db.models import Avg, Count, Prefetch, Q
from django.utils import timezone

from catalogs.services import CatalogService
from common.dates import shop_today
from inventory.models import StockMovement
from inventory.services import StockService
from prices.services import PriceService
from products.models import Attribute, AttributeValue, Product, ProductAttribute, ProductImage, ProductVariant
from rest_utils.fields import product_images_prefetch

PAGE_SIZE = 20

ORDERINGS = {
    "newest": ("-id",),
    "name": ("name", "id"),
    "price": ("current_price", "id"),
    "-price": ("-current_price", "-id"),
}


class ProductStatus:
    """Where a product stands for shoppers. ``UNDATED`` products never show: the shop needs both dates."""

    ACTIVE, SCHEDULED, EXPIRED, INACTIVE, UNDATED = "active", "scheduled", "expired", "inactive", "undated"
    LABELS = {
        ACTIVE: "Active",
        SCHEDULED: "Scheduled",
        EXPIRED: "Expired",
        INACTIVE: "Inactive",
        UNDATED: "No dates",
    }

    @classmethod
    def of(cls, product, today=None) -> str:
        today = today or shop_today()
        if not product.is_active:
            return cls.INACTIVE
        if product.valid_from is None or product.valid_until is None:
            return cls.UNDATED
        if product.valid_from > today:
            return cls.SCHEDULED
        if product.valid_until < today:
            return cls.EXPIRED
        return cls.ACTIVE

    @classmethod
    def q(cls, status, today) -> Q:
        """Filter for products in ``status`` on the day ``today``; the same rule as ``of``."""
        dated = Q(valid_from__isnull=False, valid_until__isnull=False)
        return {
            cls.ACTIVE: Q(is_active=True, valid_from__lte=today, valid_until__gte=today),
            cls.SCHEDULED: Q(is_active=True, valid_from__gt=today) & dated,
            cls.EXPIRED: Q(is_active=True, valid_until__lt=today, valid_from__lte=today),
            cls.INACTIVE: Q(is_active=False),
            cls.UNDATED: Q(is_active=True) & ~dated,
        }[status]


class StockLevel:
    """Stock filters for tracked products: ``LOW`` is 1 to the low-stock threshold, ``OUT`` is nothing to sell."""

    LOW, OUT = "low", "out"
    LABELS = {LOW: "Low stock", OUT: "Out of stock"}

    @classmethod
    def q(cls, level, threshold) -> Q:
        """Filter on products annotated with ``total_stock``."""
        tracked = Q(track_stock=True, pre_order=False)
        if level == cls.LOW:
            return tracked & Q(total_stock__gte=1, total_stock__lte=threshold)
        return tracked & (Q(total_stock__isnull=True) | Q(total_stock=0))


class ProductQueries:
    """What the dashboard reads about products: the list, one product's page and its history."""

    model = Product

    def list_products(self, search="", status="", catalog="", stock="", ordering="newest", page=1):
        """A page of products, each annotated with ``current_price``, ``total_stock`` and ``variant_count``."""
        today = shop_today()
        products = self.model.objects.annotate(
            current_price=PriceService().current_price_expression(today),
            total_stock=StockService.total_stock_expression(),
            variant_count=Count("variants", filter=Q(variants__is_active=True), distinct=True),
        ).prefetch_related(product_images_prefetch())
        if search:
            products = products.filter(Q(name__icontains=search) | Q(code__icontains=search))
        if status in ProductStatus.LABELS:
            products = products.filter(ProductStatus.q(status, today))
        if catalog:
            products = products.filter(catalog_products__catalog__code=catalog)
        if stock in StockLevel.LABELS:
            products = products.filter(StockLevel.q(stock, self.low_stock_threshold()))
        products = products.order_by(*ORDERINGS.get(ordering, ORDERINGS["newest"]))
        return Paginator(products, PAGE_SIZE).get_page(page)

    def summary(self) -> dict:
        """
        The figures over the list: all products and those added in the last 30 days, products on sale,
        and products on sale that are low on or out of stock.
        """
        on_sale = ProductStatus.q(ProductStatus.ACTIVE, shop_today())
        threshold = self.low_stock_threshold()
        figures = self.model.objects.annotate(total_stock=StockService.total_stock_expression()).aggregate(
            total=Count("pk"),
            added=Count("pk", filter=Q(created_at__gte=timezone.now() - timedelta(days=30))),
            on_sale=Count("pk", filter=on_sale),
            low=Count("pk", filter=on_sale & StockLevel.q(StockLevel.LOW, threshold)),
            out=Count("pk", filter=on_sale & StockLevel.q(StockLevel.OUT, threshold)),
        )
        return {**figures, "threshold": threshold}

    def find_product(self, code) -> Product | None:
        return self.model.objects.select_related("created_by", "updated_by").filter(code=code).first()

    @staticmethod
    def product_summary(product) -> dict:
        """The figures beside a product's details: variants, stock, images, catalogs and its rating."""
        variants = ProductVariant.objects.filter(product=product, is_active=True)
        reviews = product.reviews.filter(is_hidden=False).aggregate(count=Count("pk"), average=Avg("rating"))
        return {
            "variant_count": variants.count(),
            "total_stock": Product.objects.filter(pk=product.pk).annotate(
                total=StockService.total_stock_expression()).values_list("total", flat=True).first(),
            "image_count": ProductImage.objects.filter(product=product).count(),
            "catalogs": list(CatalogService().get_product_catalogs(product)),
            "review_count": reviews["count"],
            "average_rating": reviews["average"],
        }

    @staticmethod
    def catalog_choices():
        return CatalogService().get_active_catalog_list()

    @staticmethod
    def product_catalog_ids(product) -> list[int]:
        return list(product.catalog_products.values_list("catalog_id", flat=True))

    @staticmethod
    def current_price(product):
        return PriceService().get_product_price(product)

    @staticmethod
    def variants(product, has_options):
        """
        The product's variants in order, inactive ones included. With options, the default variant is
        left out unless it still holds stock (it can't be sold, only emptied).
        """
        variants = ProductVariant.objects.filter(product=product).order_by("sort_order", "id")
        if has_options:
            variants = variants.exclude(is_default=True, stock=0)
        return list(variants)

    @staticmethod
    def attributes_with_values():
        """Every attribute with its values in order: the choices of the options form."""
        return list(Attribute.objects.prefetch_related(
            Prefetch("values", queryset=AttributeValue.objects.order_by("sort_order", "id"))))

    @staticmethod
    def option_picks(product) -> dict[int, set[int]]:
        """``{attribute id: {offered value ids}}`` for the product's attributes."""
        picks = {}
        for product_attribute in ProductAttribute.objects.filter(product=product).prefetch_related("values"):
            picks[product_attribute.attribute_id] = {value.pk for value in product_attribute.values.all()}
        return picks

    @staticmethod
    def offered_values(product):
        """Values the product is sold in, for tagging images (e.g. Colour: Red)."""
        return AttributeValue.objects.filter(product_attributes__product=product).select_related(
            "attribute").order_by("attribute__sort_order", "attribute_id", "sort_order", "id")

    @staticmethod
    def images(product):
        return list(ProductImage.objects.filter(product=product).select_related("attribute_value__attribute"))

    @staticmethod
    def find_image(product, image_id) -> ProductImage | None:
        return ProductImage.objects.filter(product=product, pk=image_id).first()

    @staticmethod
    def option_names(product) -> list[str]:
        """The names of the product's options, in the shop's order ("Size", "Colour")."""
        return list(ProductAttribute.objects.filter(product=product).order_by(
            "attribute__sort_order", "attribute_id").values_list("attribute__name", flat=True))

    @staticmethod
    def variant_values(product) -> dict[int, list[tuple[int, int, str]]]:
        """``{variant id: [(value id, attribute id, value name)]}`` for the product's variants that have values."""
        values = {}
        rows = ProductVariant.attribute_values.through.objects.filter(productvariant__product=product)
        for variant_id, *value in rows.values_list("productvariant_id", "attributevalue_id",
                                                   "attributevalue__attribute_id", "attributevalue__value"):
            values.setdefault(variant_id, []).append(tuple(value))
        return values

    @staticmethod
    def option_names_by_id(product) -> dict[int, str]:
        """``{attribute id: name}`` for the product's options."""
        return dict(ProductAttribute.objects.filter(product=product).values_list("attribute_id", "attribute__name"))

    @staticmethod
    def find_variant(product, code) -> ProductVariant | None:
        return ProductVariant.objects.filter(product=product, code=code).select_related("product").first()

    @staticmethod
    def movements(product):
        """The product's stock movements, newest first."""
        return StockMovement.objects.filter(product=product).select_related(
            "variant", "order", "created_by").order_by("-id")

    def recent_movements(self, product, limit=20):
        return list(self.movements(product)[:limit])

    def movements_page(self, product, page=1):
        return Paginator(self.movements(product), 50).get_page(page)

    @staticmethod
    def price_windows(product):
        return list(PriceService().get_price_windows(product))

    @staticmethod
    def next_free_day(product, today):
        return PriceService().next_free_day(product, on=today)

    @staticmethod
    def find_price(product, price_id):
        return PriceService().get_price_windows(product).filter(pk=price_id).first()

    @staticmethod
    def low_stock_threshold() -> int:
        return StockService().get_low_stock_threshold()
