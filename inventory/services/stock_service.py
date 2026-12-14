from collections import defaultdict

from django.db import transaction
from django.db.models import F, Sum

from inventory.constants import StockReason
from inventory.exceptions import InsufficientStockException
from inventory.models import StockMovement, StockSettings
from products.models import Product


class StockService:
    """
    The only place that changes a product's stock. Every change locks the product row and writes
    a StockMovement with the resulting count.
    """

    # --- reading ---------------------------------------------------------------------------

    @staticmethod
    def orderable_quantity(product) -> int | None:
        """How many units can be ordered now; ``None`` means unlimited."""
        if not product.track_stock or product.pre_order:
            return None
        return max(product.stock, 0)

    def in_stock(self, product) -> bool:
        quantity = self.orderable_quantity(product)
        return quantity is None or quantity > 0

    def stock_left(self, product, threshold) -> int | None:
        """The stock count when it's low (1..threshold) and limits ordering; otherwise ``None``."""
        quantity = self.orderable_quantity(product)
        if quantity is None or not 1 <= quantity <= threshold:
            return None
        return quantity

    def get_low_stock_threshold(self) -> int:
        return StockSettings.load().low_stock_threshold

    def refresh(self, product):
        """Re-read the stock fields of ``product`` (e.g. one from the cache) from the database."""
        fresh = Product.objects.values("track_stock", "stock", "pre_order").get(pk=product.pk)
        for field, value in fresh.items():
            setattr(product, field, value)
        return product

    # --- changing --------------------------------------------------------------------------

    @transaction.atomic
    def record(self, product, change, reason, *, order=None, note="", user=None) -> StockMovement:
        """Add ``change`` (may be negative) to the product's stock and log it. Updates ``product`` in place."""
        locked = Product.objects.select_for_update().only("stock").get(pk=product.pk)
        stock_after = locked.stock + change
        Product.objects.filter(pk=product.pk).update(stock=F("stock") + change)
        product.stock = stock_after
        return StockMovement.objects.create(
            product=product, change=change, stock_after=stock_after, reason=reason,
            order=order, note=note, created_by=user,
        )

    def reserve(self, lines):
        """
        Lock the products of ``lines`` (dicts with ``product`` and ``quantity``) and check there is
        enough stock for each. Raises InsufficientStockException listing every short line.
        Call inside the checkout transaction, then ``record_sales`` once the order exists.
        """
        ids = sorted({line["product"].pk for line in lines})
        # A fixed lock order, so two checkouts sharing products can't deadlock.
        locked = {product.pk: product for product in Product.objects.select_for_update().filter(pk__in=ids).order_by("pk")}
        short = []
        for line in lines:
            product = locked[line["product"].pk]
            available = self.orderable_quantity(product)
            if available is not None and line["quantity"] > available:
                short.append({"product_code": product.code, "product_name": product.name, "available": available})
            line["product"].track_stock, line["product"].stock = product.track_stock, product.stock
        if short:
            raise InsufficientStockException(errors=short)

    def record_sales(self, order, lines):
        """Take the stock of tracked products for ``order``. Untracked products write nothing."""
        for line in lines:
            if line["product"].track_stock:
                self.record(line["product"], -line["quantity"], StockReason.SALE, order=order)

    @transaction.atomic
    def return_for_order(self, order):
        """
        Put back what ``order`` took and hasn't returned yet. Safe to call more than once: only the
        outstanding amount per product (sales minus earlier returns) is returned.
        """
        outstanding = defaultdict(int)
        rows = (
            StockMovement.objects.filter(order=order, reason__in=(StockReason.SALE, StockReason.CANCELLATION))
            .values("product").annotate(total=Sum("change"))
        )
        for row in rows:
            outstanding[row["product"]] -= row["total"]
        for product in Product.objects.filter(pk__in=[pk for pk, units in outstanding.items() if units > 0]).order_by("pk"):
            self.record(product, outstanding[product.pk], StockReason.CANCELLATION, order=order)
