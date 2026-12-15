from datetime import timedelta
from decimal import Decimal

import pytest
from django.conf import settings
from django.urls import reverse
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APIClient


# urls/views for tests
PRODUCT_CODE = "factory-test"
PRODUCT_LIST_URL = reverse(f"{settings.API_VERSION_NAMESPACE}:products:product-list")
PRODUCT_DETAILS_URL = reverse(
    f"{settings.API_VERSION_NAMESPACE}:products:product-details", kwargs={"code": PRODUCT_CODE}
)

# We need this to save instance to test DB. Otherwise, We can't save the instance to model.
pytestmark = pytest.mark.django_db


@pytest.fixture
def new_product(db, product_factory):
    # FactoryBoy Provide us two builds in strategy one just use the object or save it to test database
    # for 1st strategy we call method build and for second we call method create
    # product_obj = product_factory.build()  # this will create object instance
    # product_obj = product_factory.create()  # this will create instance in test DB.

    product_obj = product_factory.create(code=PRODUCT_CODE)
    return product_obj


class TestProductListAPI:

    def test_product_list_api_for_empty_product(self):
        response = APIClient().get(PRODUCT_LIST_URL)

        assert response.status_code == status.HTTP_200_OK
        assert "next" in response.data
        assert "previous" in response.data
        assert response.data['count'] == 0

    def test_product_list_api_for_containing_product(self, new_product):
        response = APIClient().get(PRODUCT_LIST_URL)
        data = response.json()["results"][0]

        assert response.status_code == status.HTTP_200_OK
        assert response.data['count'] == 1

        assert "next" in response.data
        assert "previous" in response.data
        assert data.get("code") == PRODUCT_CODE

    @pytest.mark.parametrize(
        "overrides",
        [
            pytest.param({"is_active": False}, id="inactive"),
            pytest.param({"valid_until": timezone.now() - timedelta(days=1)}, id="expired"),
            pytest.param({"valid_from": timezone.now() + timedelta(days=1)}, id="not-yet-valid"),
            pytest.param({"valid_from": None, "valid_until": None}, id="no-validity-window"),
        ],
    )
    def test_product_list_api_excludes_unavailable_product(self, product_factory, overrides):
        product_factory.create(**overrides)

        response = APIClient().get(PRODUCT_LIST_URL)

        assert response.status_code == status.HTTP_200_OK
        assert response.data['count'] == 0


class TestProductDetailsAPI:

    def test_product_details_api_for_empty_product(self):
        response = APIClient().get(PRODUCT_DETAILS_URL)

        assert response.status_code == status.HTTP_404_NOT_FOUND
        assert response.data["error_code"] == "PRODUCT_NOT_FOUND"
        assert PRODUCT_CODE in response.data["message"]
        assert response.data["errors"] == []

    def test_product_details_api_for_existing_product(self, new_product):
        response = APIClient().get(PRODUCT_DETAILS_URL)

        assert response.status_code == status.HTTP_200_OK
        assert set(response.data) == {
            "code",
            "name",
            "is_active",
            "short_description",
            "long_description",
            "valid_from",
            "valid_until",
            "pre_order",
            "in_stock",
            "stock_left",
            "images",
            "has_variants",
            "options",
            "variants",
            "price",
            "catalogs",
            "average_rating",
            "review_count",
            "rating_breakdown",
            "in_wishlist",
            "my_review",
            "can_review",
        }
        assert response.data.get("code") == PRODUCT_CODE
        assert response.data.get("name") == new_product.name

    def test_details_return_the_current_price(self, new_product, price_factory):
        assert APIClient().get(PRODUCT_DETAILS_URL).json()["price"] == "100.00000"  # default price

        # The product is now cached; a sale that starts still shows on the next request.
        price_factory.create(product=new_product, amount=Decimal("80.00"))
        assert APIClient().get(PRODUCT_DETAILS_URL).json()["price"] == "80.00000"

    def test_details_list_the_active_catalogs_in_catalog_order(
        self, new_product, catalog_factory, catalog_product_factory
    ):
        assert APIClient().get(PRODUCT_DETAILS_URL).json()["catalogs"] == []

        # The product is now cached; catalogs it is added to still show on the next request.
        later = catalog_factory.create(code="later", name="Later", sort_order=2)
        first = catalog_factory.create(code="first", name="First", sort_order=1)
        hidden = catalog_factory.create(code="hidden", is_active=False)
        for catalog in (later, first, hidden):
            catalog_product_factory.create(catalog=catalog, product=new_product)
        catalog_factory.create(code="unrelated")

        assert APIClient().get(PRODUCT_DETAILS_URL).json()["catalogs"] == [
            {"code": "first", "name": "First"},
            {"code": "later", "name": "Later"},
        ]
