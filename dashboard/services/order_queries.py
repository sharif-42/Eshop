import re
from decimal import Decimal
from datetime import timedelta
from uuid import UUID

from django.core.paginator import Paginator
from django.db.models import CharField, Count, Q, Sum
from django.db.models.functions import Cast
from django.utils import timezone

from common.margins import margin
from orders.constants import STATUS_TRANSITIONS, OrderStatus
from orders.models import Order, OrderStatusChange

PAGE_SIZE = 20


class OrderQueries:
    """What the dashboard reads about orders: the list, its figures and one order's page."""

    model = Order

    def list_orders(self, search="", status="", page=1, user=None):
        """A page of orders, newest first, each annotated with ``item_count`` (units)."""
        orders = self.model.objects.select_related("user").annotate(item_count=Sum("items__quantity"))
        if user is not None:
            orders = orders.filter(user=user)
        if status in OrderStatus.values:
            orders = orders.filter(status=status)
        if search:
            orders = orders.filter(self._search_q(orders, search))
        return Paginator(orders.order_by("-created_at", "-id"), PAGE_SIZE).get_page(page)

    @staticmethod
    def _search_q(orders, search) -> Q:
        """Order number (start of the UUID), customer or recipient name, or phone digits."""
        number = search.lstrip("#").strip().lower()
        q = Q(pk__in=orders.annotate(uuid_text=Cast("uuid", CharField()))
              .filter(uuid_text__startswith=number).values("pk")) if number else Q()
        q |= Q(recipient_name__icontains=search) | Q(user__first_name__icontains=search) \
            | Q(user__last_name__icontains=search)
        digits = re.sub(r"\D", "", search).removeprefix("88").removeprefix("0")
        if len(digits) >= 4:
            q |= Q(phone_number__contains=digits) | Q(user__phone_number__contains=digits)
        return q

    def summary(self) -> dict:
        """Orders waiting at each step, and delivered orders (count and total) in the last 30 days."""
        delivered_lately = OrderStatusChange.objects.filter(
            status=OrderStatus.DELIVERED, created_at__gte=timezone.now() - timedelta(days=30)).values("order_id")
        recent = Q(status=OrderStatus.DELIVERED, pk__in=delivered_lately)
        return self.model.objects.aggregate(
            pending=Count("pk", filter=Q(status=OrderStatus.PENDING)),
            confirmed=Count("pk", filter=Q(status=OrderStatus.CONFIRMED)),
            shipped=Count("pk", filter=Q(status=OrderStatus.SHIPPED)),
            delivered=Count("pk", filter=recent),
            delivered_total=Sum("total", filter=recent),
        )

    def find_order(self, uuid) -> Order | None:
        try:
            uuid = UUID(str(uuid))
        except ValueError:
            return None
        return self.model.objects.select_related("user").filter(uuid=uuid).first()

    @staticmethod
    def items(order):
        return list(order.items.all())

    @staticmethod
    def profit(order, items):
        """
        Sales (turnover) and profit of an order's goods. Lines with no purchase price copied at checkout
        are left out of the cost and profit, and counted in ``missing``. The delivery charge is not sales:
        it pays for the delivery.
        """
        known = [item for item in items if item.unit_cost is not None]
        for item in known:
            item.margin = margin(item.unit_price, item.unit_cost)
        covered = sum((item.line_total for item in known), Decimal("0"))
        cost = sum((item.unit_cost * item.quantity for item in known), Decimal("0"))
        result = margin(covered, cost) if known else None
        return {
            "sales": order.subtotal,
            "cost": cost if known else None,
            "profit": result.profit if result else None,
            "percent": result.percent if result else None,
            "missing": len(items) - len(known),
            "cancelled": order.status == OrderStatus.CANCELLED,
        }

    @staticmethod
    def timeline(order):
        return list(order.status_changes.select_related("changed_by"))

    @staticmethod
    def next_statuses(order) -> list[str]:
        """The moves the order can make now, in the order staff take them."""
        allowed = STATUS_TRANSITIONS[order.status]
        steps = (OrderStatus.CONFIRMED, OrderStatus.SHIPPED, OrderStatus.DELIVERED, OrderStatus.CANCELLED)
        return [status for status in steps if status in allowed]
