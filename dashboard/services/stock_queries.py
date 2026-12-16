from django.core.paginator import Paginator
from django.db.models import Count, Q, Sum, Value
from django.db.models.functions import Coalesce, Greatest

from inventory.constants import StockReason
from inventory.models import StockMovement
from inventory.services import StockService
from products.models import ProductVariant
from rest_utils.fields import product_images_prefetch

PAGE_SIZE = 20
MOVEMENTS_PAGE_SIZE = 50


class VariantStockLevel:
    """Stock filters for variants that can run out (tracked, not pre-order)."""

    LOW, OUT = "low", "out"
    LABELS = {LOW: "Low stock", OUT: "Out of stock"}

    @classmethod
    def q(cls, level, threshold) -> Q:
        if level == cls.LOW:
            return Q(stock__gte=1, stock__lte=threshold)
        return Q(stock__lte=0)


class StockQueries:
    """What the stock overview reads: variants that track stock, their figures, and all movements."""

    @staticmethod
    def tracked_variants():
        """Active variants of products that track stock."""
        return ProductVariant.objects.filter(is_active=True, product__track_stock=True)

    def list_variants(self, search="", level="", page=1):
        """A page of tracked variants, lowest stock first, with their products and images."""
        variants = self.tracked_variants().select_related("product").prefetch_related(
            product_images_prefetch("product__images"))
        if search:
            variants = variants.filter(Q(product__name__icontains=search) | Q(name__icontains=search)
                                       | Q(code__icontains=search))
        if level in VariantStockLevel.LABELS:
            variants = variants.filter(product__pre_order=False).filter(
                VariantStockLevel.q(level, self.low_stock_threshold()))
        return Paginator(variants.order_by("stock", "product__name", "sort_order", "id"), PAGE_SIZE).get_page(page)

    def summary(self) -> dict:
        threshold = self.low_stock_threshold()
        can_run_out = Q(product__pre_order=False)
        figures = self.tracked_variants().aggregate(
            variants=Count("pk"),
            low=Count("pk", filter=can_run_out & VariantStockLevel.q(VariantStockLevel.LOW, threshold)),
            out=Count("pk", filter=can_run_out & VariantStockLevel.q(VariantStockLevel.OUT, threshold)),
            units=Coalesce(Sum(Greatest("stock", Value(0))), 0),
        )
        return {**figures, "threshold": threshold}

    @staticmethod
    def find_variant(code) -> ProductVariant | None:
        return ProductVariant.objects.select_related("product").filter(code=code).first()

    @staticmethod
    def movements_page(reason="", search="", page=1):
        movements = StockMovement.objects.select_related("variant", "product", "order", "created_by")
        if reason in StockReason.values:
            movements = movements.filter(reason=reason)
        if search:
            movements = movements.filter(Q(product__name__icontains=search) | Q(variant__code__icontains=search))
        return Paginator(movements.order_by("-created_at", "-id"), MOVEMENTS_PAGE_SIZE).get_page(page)

    @staticmethod
    def low_stock_threshold() -> int:
        return StockService().get_low_stock_threshold()
