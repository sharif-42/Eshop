from collections import defaultdict

from django.db import transaction
from django.db.models import F, IntegerField, OuterRef, Q, Subquery, Sum, Value
from django.db.models.functions import Greatest

from inventory.constants import StockReason
from inventory.exceptions import InsufficientStockException
from inventory.models import StockMovement, StockSettings
from products.models import Product, ProductVariant


class StockService:
    """
    The only place that changes stock. Stock is kept per variant; ``track_stock`` and ``pre_order``
    are product settings that apply to all its variants. Every change locks the variant row and
    writes a StockMovement with the resulting count.
    """

    # --- reading ---------------------------------------------------------------------------

    @staticmethod
    def _orderable(product, stock) -> int | None:
        if not product.track_stock or product.pre_order:
            return None
        return max(stock, 0)

    def orderable_quantity(self, variant) -> int | None:
        """How many units of ``variant`` can be ordered now; ``None`` means unlimited."""
        return self._orderable(variant.product, variant.stock)

    def product_orderable_quantity(self, product) -> int | None:
        """
        Units of all the product's active variants together; ``None`` means unlimited. 0 when no
        variant is active, even for untracked products: there is nothing to buy.
        """
        total = self.total_stock(product)
        if total is None:
            return 0
        return self._orderable(product, total)

    def in_stock(self, item) -> bool:
        """``item`` is a product (any active variant can be ordered) or a variant."""
        quantity = self._quantity(item)
        return quantity is None or quantity > 0

    def stock_left(self, item, threshold) -> int | None:
        """The stock count of a product or variant when it's low (1..threshold) and limits ordering."""
        quantity = self._quantity(item)
        if quantity is None or not 1 <= quantity <= threshold:
            return None
        return quantity

    def _quantity(self, item):
        if isinstance(item, Product):
            return self.product_orderable_quantity(item)
        return self.orderable_quantity(item)

    @staticmethod
    def orderable_variant_q():
        """A filter on ProductVariant rows that can be ordered now: same rule as ``orderable_quantity`` > 0."""
        return Q(product__track_stock=False) | Q(product__pre_order=True) | Q(stock__gt=0)

    @staticmethod
    def total_stock_expression():
        """
        For annotating products as ``total_stock``: units in stock over their active variants;
        NULL when no variant is active.
        """
        units = (
            ProductVariant.objects.filter(product=OuterRef("pk"), is_active=True)
            .values("product").annotate(total=Sum(Greatest(F("stock"), Value(0)))).values("total")
        )
        return Subquery(units, output_field=IntegerField())

    def total_stock(self, product) -> int | None:
        """The ``total_stock`` annotation when present, otherwise read (and kept) from the database."""
        if not hasattr(product, "total_stock"):
            product.total_stock = Product.objects.filter(pk=product.pk).annotate(
                total=self.total_stock_expression()).values_list("total", flat=True).get()
        return product.total_stock

    def get_low_stock_threshold(self) -> int:
        return StockSettings.load().low_stock_threshold

    @staticmethod
    def set_low_stock_threshold(value, user=None) -> int:
        """Change the shop-wide threshold (at least 1); shoppers see how many are left at or below it."""
        settings = StockSettings.load()
        settings.low_stock_threshold = value
        settings.updated_by = user
        settings.save()  # full_clean refuses values below 1
        return settings.low_stock_threshold

    def refresh(self, product):
        """Re-read the stock settings and totals of ``product`` (e.g. one from the cache) from the database."""
        fresh = Product.objects.filter(pk=product.pk).annotate(total_stock=self.total_stock_expression()).values(
            "track_stock", "pre_order", "total_stock").get()
        for field, value in fresh.items():
            setattr(product, field, value)
        return product

    # --- changing --------------------------------------------------------------------------

    @staticmethod
    def manual_change_error(variant, change, reason) -> str | None:
        """Why staff can't make this restock or adjustment, or None if they can."""
        if change == 0:
            return "Enter a positive or negative number of units."
        if reason == StockReason.RESTOCK and change < 0:
            return "A restock adds units; use an adjustment to remove them."
        if variant.stock + change < 0:
            return f"Stock can't go below 0 (now {variant.stock})."
        return None

    @transaction.atomic
    def record(self, variant, change, reason, *, order=None, note="", user=None) -> StockMovement:
        """Add ``change`` (may be negative) to the variant's stock and log it. Updates ``variant`` in place."""
        locked = ProductVariant.objects.select_for_update().only("stock").get(pk=variant.pk)
        stock_after = locked.stock + change
        ProductVariant.objects.filter(pk=variant.pk).update(stock=F("stock") + change)
        variant.stock = stock_after
        return StockMovement.objects.create(
            variant=variant, product_id=variant.product_id, change=change, stock_after=stock_after,
            reason=reason, order=order, note=note, created_by=user,
        )

    def reserve(self, lines):
        """
        Lock the variants of ``lines`` (dicts with ``product``, ``variant`` and ``quantity``) and check
        there is enough stock for each. Raises InsufficientStockException listing every short line.
        Call inside the checkout transaction, then ``record_sales`` once the order exists.
        """
        ids = sorted({line["variant"].pk for line in lines})
        # A fixed lock order, so two checkouts sharing variants can't deadlock.
        locked = {
            variant.pk: variant
            for variant in ProductVariant.objects.select_for_update(of=("self",)).select_related("product")
            .filter(pk__in=ids).order_by("pk")
        }
        short = []
        for line in lines:
            variant = locked[line["variant"].pk]
            available = self.orderable_quantity(variant)
            if available is not None and line["quantity"] > available:
                short.append(insufficient_stock_details(variant, available))
            line["variant"].stock = variant.stock
            line["product"].track_stock, line["product"].pre_order = variant.product.track_stock, variant.product.pre_order
        if short:
            raise InsufficientStockException(errors=short)

    def record_sales(self, order, lines):
        """Take the stock of tracked products for ``order``. Untracked products write nothing."""
        for line in lines:
            if line["product"].track_stock:
                self.record(line["variant"], -line["quantity"], StockReason.SALE, order=order)

    @transaction.atomic
    def return_for_order(self, order):
        """
        Put back what ``order`` took and hasn't returned yet. Safe to call more than once: only the
        outstanding amount per variant (sales minus earlier returns) is returned.
        """
        outstanding = defaultdict(int)
        rows = (
            StockMovement.objects.filter(order=order, reason__in=(StockReason.SALE, StockReason.CANCELLATION))
            .values("variant").annotate(total=Sum("change"))
        )
        for row in rows:
            outstanding[row["variant"]] -= row["total"]
        owed = [pk for pk, units in outstanding.items() if units > 0]
        for variant in ProductVariant.objects.filter(pk__in=owed).order_by("pk"):
            self.record(variant, outstanding[variant.pk], StockReason.CANCELLATION, order=order)


def insufficient_stock_details(variant, available) -> dict:
    """The ``errors`` entry of INSUFFICIENT_STOCK for one variant."""
    product = variant.product
    return {
        "product_code": product.code, "product_name": product.name,
        "variant_code": variant.code, "variant_name": variant.name, "available": available,
    }
