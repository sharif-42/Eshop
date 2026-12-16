from datetime import datetime, timezone as dt_timezone
from decimal import Decimal

import pytest
from django.urls import reverse
from django.utils import timezone

from dashboard.charts import daily_bars
from dashboard.services import HomeQueries
from orders.constants import OrderStatus
from orders.models import Order
from orders.tests.factories import OrderFactory, OrderItemFactory

pytestmark = pytest.mark.django_db

NOW = datetime(2026, 12, 17, 4, 0, tzinfo=dt_timezone.utc)  # 10:00 in Dhaka


def placed(user, at, total, status=OrderStatus.PENDING):
    order = OrderFactory(user=user, total=Decimal(total), status=status)
    OrderItemFactory(order=order, quantity=2, line_total=Decimal(total))
    Order.objects.filter(pk=order.pk).update(created_at=at)
    return order


class TestOverview:
    def test_figures_count_shop_days_and_leave_out_cancelled_orders(self, make_user):
        user = make_user("01722222222")
        placed(user, datetime(2026, 12, 16, 19, 30, tzinfo=dt_timezone.utc), "500")  # 17 Dec 01:30 in Dhaka
        placed(user, datetime(2026, 12, 16, 17, 0, tzinfo=dt_timezone.utc), "200")   # 16 Dec 23:00 in Dhaka
        placed(user, datetime(2026, 12, 17, 3, 0, tzinfo=dt_timezone.utc), "900", status=OrderStatus.CANCELLED)

        queries = HomeQueries(now=NOW)
        tiles = queries.tiles()
        days = queries.sales_by_day()

        assert (tiles["today_count"], tiles["today_value"]) == (1, Decimal("500"))
        assert (tiles["month_count"], tiles["month_value"]) == (2, Decimal("700"))
        assert tiles["pending"] == 2
        assert len(days) == 30
        assert [(d["day"].day, d["value"], d["count"]) for d in days[-2:]] == [(16, Decimal("200"), 1),
                                                                               (17, Decimal("500"), 1)]
        assert sum(item["units"] for item in queries.top_products()) == 4

    def test_a_month_without_sales_draws_no_bars(self):
        chart = daily_bars(HomeQueries(now=NOW).sales_by_day())

        assert not any(bar.path for bar in chart["bars"])
        assert chart["grid"][0]["text"] == "৳0"

    def test_home_page_shows_the_chart_and_its_table(self, staff_client, make_user):
        placed(make_user("01722222222"), timezone.now(), "1500")

        response = staff_client.get(reverse("dashboard:home"))

        assert response.status_code == 200
        assert response.content.count(b'class="chart-bar"') == 1
        assert b'id="sales-table"' in response.content
