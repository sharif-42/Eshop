from datetime import timedelta
from decimal import Decimal

import pytest
from django.conf import settings
from django.urls import reverse
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APIClient

pytestmark = pytest.mark.django_db

NAMESPACE = f"{settings.API_VERSION_NAMESPACE}:catalogs"
CATALOG_LIST_URL = reverse(f"{NAMESPACE}:catalog-list")


def catalog_url(name, code):
    return reverse(f"{NAMESPACE}:{name}", kwargs={"code": code})


class TestCatalogListAPI:

    def test_lists_only_active_catalogs_ordered_by_sort_order_then_name(self, catalog_factory):
        catalog_factory.create(code="b", name="Beta", sort_order=1)
        catalog_factory.create(code="a", name="Alpha", sort_order=1)
        catalog_factory.create(code="first", name="Zulu", sort_order=0)
        catalog_factory.create(code="hidden", name="Hidden", is_active=False)

        response = APIClient().get(CATALOG_LIST_URL)

        assert response.status_code == status.HTTP_200_OK
        assert [c["code"] for c in response.data["results"]] == ["first", "a", "b"]


class TestCatalogNotFound:

    @pytest.mark.parametrize("url_name", ["catalog-details", "catalog-products"])
    @pytest.mark.parametrize("is_active", [None, False], ids=["unknown", "inactive"])
    def test_returns_404_for_unknown_or_inactive_catalog(self, catalog_factory, url_name, is_active):
        if is_active is not None:
            catalog_factory.create(code="summer", is_active=is_active)

        response = APIClient().get(catalog_url(url_name, "summer"))

        assert response.status_code == status.HTTP_404_NOT_FOUND
        assert response.data["error_code"] == "CATALOG_NOT_FOUND"
        assert "summer" in response.data["message"]
        assert response.data["errors"] == []


class TestCatalogProductsAPI:

    def get_products(self, catalog):
        response = APIClient().get(catalog_url("catalog-products", catalog.code))
        assert response.status_code == status.HTTP_200_OK
        return response.data["results"]

    @pytest.mark.parametrize(
        "product_overrides",
        [
            pytest.param({"is_active": False}, id="inactive-product"),
            pytest.param({"valid_until": timezone.now() - timedelta(days=1)}, id="expired-product"),
            pytest.param({"valid_from": timezone.now() + timedelta(days=1)}, id="not-yet-valid-product"),
        ],
    )
    def test_excludes_hidden_products(self, catalog, product_factory, catalog_product_factory, product_overrides):
        catalog_product_factory.create(catalog=catalog, product=product_factory.create(code="shown"))
        catalog_product_factory.create(catalog=catalog, product=product_factory.create(code="hidden", **product_overrides))

        assert [p["code"] for p in self.get_products(catalog)] == ["shown"]

    def test_products_are_ordered_by_sort_order(self, catalog, product_factory, catalog_product_factory):
        for code, sort_order in [("third", 3), ("first", 1), ("second", 2)]:
            catalog_product_factory.create(catalog=catalog, product=product_factory.create(code=code), sort_order=sort_order)

        assert [p["code"] for p in self.get_products(catalog)] == ["first", "second", "third"]

    def test_price_is_covering_price_else_default_price(
        self, catalog, product_factory, catalog_product_factory, price_factory
    ):
        priced = product_factory.create(code="priced", default_price=Decimal("100"))
        unpriced = product_factory.create(code="unpriced", default_price=Decimal("50"))
        price_factory.create(product=priced, amount=Decimal("80"))
        catalog_product_factory.create(catalog=catalog, product=priced, sort_order=1)
        catalog_product_factory.create(catalog=catalog, product=unpriced, sort_order=2)

        prices = {p["code"]: p["price"] for p in self.get_products(catalog)}

        assert prices == {"priced": "80.00000", "unpriced": "50.00000"}
