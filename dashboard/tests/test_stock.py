import pytest
from django.urls import reverse

from inventory.models import StockMovement, StockSettings
from products.tests.factories import ProductFactory, default_variant

pytestmark = pytest.mark.django_db


def url(name, **kwargs):
    return reverse(f"dashboard:{name}", kwargs=kwargs)


class TestStockOverview:
    def test_lists_tracked_variants_lowest_first_with_figures(self, staff_client):
        ProductFactory(code="plenty", track_stock=True, stock=40)
        ProductFactory(code="low", track_stock=True, stock=2)
        ProductFactory(code="empty", track_stock=True, stock=0)
        ProductFactory(code="service")  # untracked: not listed

        response = staff_client.get(url("stock"))
        assert [variant.code for variant in response.context["page"]] == ["empty", "low", "plenty"]
        summary = response.context["summary"]
        assert (summary["variants"], summary["low"], summary["out"], summary["units"]) == (3, 1, 1, 42)

    def test_change_stock_keeps_the_filters_and_refuses_going_below_zero(self, staff, staff_client, htmx):
        variant = default_variant(ProductFactory(code="kettle", track_stock=True, stock=2))
        prefix = f"stock-{variant.pk}"

        refused = staff_client.post(url("stock-overview-change", variant_code="kettle"),
                                    {f"{prefix}-direction": "remove", f"{prefix}-quantity": "5", f"{prefix}-reason": "adjustment", "back": "level=low"},
                                    **htmx)
        assert "can&#x27;t go below 0" in refused.content.decode()
        assert "data-show" in refused.content.decode()
        assert f'value="remove" id="id_{prefix}-direction_1" checked' in refused.content.decode()

        saved = staff_client.post(url("stock-overview-change", variant_code="kettle"),
                                  {f"{prefix}-quantity": "10", f"{prefix}-reason": "restock", "back": "level=low"},
                                  **htmx)
        variant.refresh_from_db()
        assert variant.stock == 12
        assert saved["HX-Redirect"] == f"{url('stock')}?level=low"
        assert StockMovement.objects.filter(variant=variant, change=10, created_by=staff).exists()

    def test_threshold_setting(self, staff_client):
        staff_client.post(url("stock-settings"), {"low_stock_threshold": "3"})
        assert StockSettings.load().low_stock_threshold == 3

        staff_client.post(url("stock-settings"), {"low_stock_threshold": "0"})
        assert StockSettings.load().low_stock_threshold == 3
