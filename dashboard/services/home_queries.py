from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

from django.conf import settings
from django.db.models import Count, Q, Sum
from django.db.models.functions import Coalesce, TruncDate
from django.utils import timezone

from inventory.services import StockService
from orders.constants import OrderStatus
from orders.models import Order, OrderItem
from products.models import ProductVariant

NOT_CANCELLED = ~Q(status=OrderStatus.CANCELLED)


class HomeQueries:
    """The figures on the dashboard's overview. Days are the shop's days (DASHBOARD_TIME_ZONE)."""

    def __init__(self, now=None):
        self.zone = ZoneInfo(settings.DASHBOARD_TIME_ZONE)
        self.now = now or timezone.now()
        self.today = timezone.localtime(self.now, self.zone).date()

    def start_of(self, day):
        """The moment ``day`` starts in the shop's time zone."""
        return datetime.combine(day, time.min, tzinfo=self.zone)

    def tiles(self) -> dict:
        today = Q(created_at__gte=self.start_of(self.today))
        recent = Q(created_at__gte=self.start_of(self.today - timedelta(days=29)))
        return Order.objects.aggregate(
            today_count=Count("pk", filter=today & NOT_CANCELLED),
            today_value=Coalesce(Sum("total", filter=today & NOT_CANCELLED), 0, output_field=Order.total.field),
            pending=Count("pk", filter=Q(status=OrderStatus.PENDING)),
            confirmed=Count("pk", filter=Q(status=OrderStatus.CONFIRMED)),
            month_count=Count("pk", filter=recent & NOT_CANCELLED),
            month_value=Coalesce(Sum("total", filter=recent & NOT_CANCELLED), 0, output_field=Order.total.field),
        )

    def sales_by_day(self, days=30) -> list[dict]:
        """``[{day, value, count}]`` for the last ``days`` days, oldest first; days without orders included."""
        first = self.today - timedelta(days=days - 1)
        rows = (Order.objects.filter(NOT_CANCELLED, created_at__gte=self.start_of(first))
                .annotate(day=TruncDate("created_at", tzinfo=self.zone)).values("day")
                .annotate(value=Sum("total"), count=Count("pk")))
        by_day = {row["day"]: row for row in rows}
        result = []
        for offset in range(days):
            day = first + timedelta(days=offset)
            row = by_day.get(day, {})
            result.append({"day": day, "value": row.get("value") or 0, "count": row.get("count") or 0})
        return result

    def top_products(self, limit=5, days=30) -> list[dict]:
        """Best sellers by units in orders not cancelled: ``[{product_code, product_name, units, value}]``."""
        since = self.start_of(self.today - timedelta(days=days - 1))
        return list(OrderItem.objects.filter(order__created_at__gte=since).exclude(order__status=OrderStatus.CANCELLED)
                    .values("product_code", "product_name")
                    .annotate(units=Sum("quantity"), value=Sum("line_total"))
                    .order_by("-units", "-value")[:limit])

    @staticmethod
    def running_low(limit=6) -> list:
        """The lowest tracked variants at or below the threshold (pre-order products left out)."""
        threshold = StockService().get_low_stock_threshold()
        return list(ProductVariant.objects.filter(is_active=True, product__track_stock=True, product__pre_order=False,
                                                  stock__lte=threshold)
                    .select_related("product").order_by("stock", "product__name")[:limit])

    @staticmethod
    def latest_orders(limit=6) -> list:
        return list(Order.objects.select_related("user").order_by("-created_at", "-id")[:limit])
