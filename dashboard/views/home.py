from django.shortcuts import render
from django.views import View

from dashboard.charts import daily_bars
from dashboard.mixins import StaffRequiredMixin
from dashboard.services import HomeQueries, StockQueries


class HomeView(StaffRequiredMixin, View):
    """The overview: today's figures, sales over 30 days, best sellers, low stock and the latest orders."""

    def get(self, request):
        queries = HomeQueries()
        sales = queries.sales_by_day()
        return render(request, "dashboard/home.html", {
            "today": queries.today,
            "tiles": queries.tiles(),
            "sales": sales,
            "chart": daily_bars(sales),
            "top_products": queries.top_products(),
            "running_low": queries.running_low(),
            "low_stock_threshold": StockQueries.low_stock_threshold(),
            "latest_orders": queries.latest_orders(),
        })
