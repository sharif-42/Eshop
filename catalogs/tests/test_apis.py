import pytest
from django.conf import settings
from django.db import connection
from django.test.utils import CaptureQueriesContext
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
        assert response.data["results"][0] == {"code": "first", "name": "Zulu", "description": "Top picks", "sort_order": 0,
                                               "images": []}

    def test_lists_each_catalogs_images_in_order_with_absolute_urls(self, catalog_factory, catalog_image_factory):
        eid = catalog_factory.create(code="eid")
        catalog_image_factory.create(catalog=eid, sort_order=2, alt_text="Side", image__filename="side.png")
        catalog_image_factory.create(catalog=eid, sort_order=1, alt_text="Front", image__filename="front.png")
        catalog_factory.create(code="plain")

        results = APIClient().get(CATALOG_LIST_URL).data["results"]

        assert {c["code"]: c["images"] for c in results} == {
            "eid": [
                {"url": "http://testserver/media/catalogs/eid/front.webp", "alt": "Front"},
                {"url": "http://testserver/media/catalogs/eid/side.webp", "alt": "Side"},
            ],
            "plain": [],
        }

    def test_images_are_prefetched_so_more_catalogs_cost_no_more_queries(self, catalog_factory, catalog_image_factory):
        def queries_for_list():
            with CaptureQueriesContext(connection) as context:
                assert APIClient().get(CATALOG_LIST_URL).status_code == status.HTTP_200_OK
            return len(context.captured_queries)

        catalog_image_factory.create(catalog=catalog_factory.create(code="c0"))
        one = queries_for_list()
        for n in range(1, 4):
            catalog_image_factory.create(catalog=catalog_factory.create(code=f"c{n}"))

        assert queries_for_list() == one


@pytest.mark.parametrize("path", ["eid/", "eid/products/"])
def test_catalog_detail_and_products_endpoints_are_gone(catalog_factory, path):
    """Catalogs are only a filter now (GET /products/?catalog=...)."""
    catalog_factory.create(code="eid")

    assert APIClient().get(CATALOG_LIST_URL + path).status_code == status.HTTP_404_NOT_FOUND
