import pytest
from django.conf import settings
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APIClient

pytestmark = pytest.mark.django_db

CATALOG_LIST_URL = reverse(f"{settings.API_VERSION_NAMESPACE}:catalogs:catalog-list")


class TestCatalogListAPI:

    def test_lists_only_active_catalogs_ordered_by_sort_order_then_name(self, catalog_factory):
        catalog_factory.create(code="b", name="Beta", sort_order=1)
        catalog_factory.create(code="a", name="Alpha", sort_order=1)
        catalog_factory.create(code="first", name="Zulu", sort_order=0, description="Top picks")
        catalog_factory.create(code="hidden", name="Hidden", is_active=False)

        response = APIClient().get(CATALOG_LIST_URL)

        assert response.status_code == status.HTTP_200_OK
        assert [c["code"] for c in response.data["results"]] == ["first", "a", "b"]
        assert response.data["results"][0] == {"code": "first", "name": "Zulu", "description": "Top picks", "sort_order": 0}


@pytest.mark.parametrize("path", ["eid/", "eid/products/"])
def test_catalog_detail_and_products_endpoints_are_gone(catalog_factory, path):
    """Catalogs are only a filter now (GET /products/?catalog=...)."""
    catalog_factory.create(code="eid")

    assert APIClient().get(CATALOG_LIST_URL + path).status_code == status.HTTP_404_NOT_FOUND
