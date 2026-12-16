import re

from django.core.paginator import Paginator
from django.db.models import Count, Q, Sum

from orders.constants import OrderStatus
from reviews.models import Review
from users.models import Address, User, UserLoginLog

PAGE_SIZE = 20


class CustomerStatus:
    ACTIVE, BLOCKED = "active", "blocked"
    LABELS = {ACTIVE: "Active", BLOCKED: "Blocked"}


class CustomerQueries:
    """What the dashboard reads about customers (non-staff accounts) and one customer's page."""

    model = User

    def list_customers(self, search="", status="", page=1):
        """A page of customers, newest first, with ``order_count`` and ``spent`` (delivered orders)."""
        customers = self.model.objects.filter(is_staff=False).annotate(
            order_count=Count("orders", distinct=True),
            spent=Sum("orders__total", filter=Q(orders__status=OrderStatus.DELIVERED)),
        )
        if status == CustomerStatus.BLOCKED:
            customers = customers.filter(is_blocked=True)
        elif status == CustomerStatus.ACTIVE:
            customers = customers.filter(is_blocked=False)
        if search:
            customers = customers.filter(self._search_q(search))
        return Paginator(customers.order_by("-joined_date", "-id"), PAGE_SIZE).get_page(page)

    @staticmethod
    def _search_q(search) -> Q:
        q = Q(first_name__icontains=search) | Q(last_name__icontains=search) | Q(email__icontains=search)
        digits = re.sub(r"\D", "", search).removeprefix("88").removeprefix("0")
        if len(digits) >= 4:
            q |= Q(phone_number__contains=digits)
        return q

    def find_customer(self, pk) -> User | None:
        """Any account, staff included: staff can place orders too. Only customers can be blocked."""
        return self.model.objects.filter(pk=pk).first()

    @staticmethod
    def address(user) -> Address | None:
        return Address.objects.filter(user=user).select_related("area__district__division").first()

    @staticmethod
    def spent(user):
        """Total of the customer's delivered orders."""
        return user.orders.filter(status=OrderStatus.DELIVERED).aggregate(total=Sum("total"))["total"] or 0

    @staticmethod
    def reviews(user):
        return list(Review.objects.filter(user=user).select_related("product").order_by("-created_at"))

    @staticmethod
    def login_attempts(user, limit=10):
        return list(UserLoginLog.objects.filter(user=user).order_by("-attempted_time")[:limit])
