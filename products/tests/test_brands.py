import pytest
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APIClient

from products.tests.factories import BrandFactory, ProductFactory

pytestmark = pytest.mark.django_db

LIST_URL = reverse("api/v1/:products:product-list")
FILTERS_URL = reverse("api/v1/:products:product-filters")


def get(url, **params):
    response = APIClient().get(url, params)
    assert response.status_code == status.HTTP_200_OK, response.data
    return response.data


def brand_counts(**params):
    return {row["code"]: (row["count"], row["selected"]) for row in get(FILTERS_URL, **params)["brands"]}


@pytest.fixture
def shelf():
    """Two Samsonite bags, one Apple laptop, one product without a brand, and a brand turned off."""
    samsonite, apple = BrandFactory(name="Samsonite", code="samsonite"), BrandFactory(name="Apple", code="apple")
    retired = BrandFactory(name="Old", code="old", is_active=False)
    ProductFactory(code="tote", brand=samsonite)
    ProductFactory(code="duffel", brand=samsonite)
    ProductFactory(code="macbook", brand=apple)
    ProductFactory(code="plain")
    ProductFactory(code="vintage", brand=retired)
    return samsonite


def test_the_list_shows_each_products_brand_and_none_for_an_inactive_one(shelf):
    brands = {item["code"]: item["brand"] for item in get(LIST_URL)["results"]}

    assert brands["tote"] == {"code": "samsonite", "name": "Samsonite"}
    assert brands["plain"] is None
    assert brands["vintage"] is None


def test_the_list_filters_by_one_or_more_brands_and_ignores_an_inactive_one(shelf):
    assert {item["code"] for item in get(LIST_URL, brand="samsonite")["results"]} == {"tote", "duffel"}
    assert {item["code"] for item in get(LIST_URL, brand="Samsonite, apple")["results"]} == {"tote", "duffel", "macbook"}
    assert get(LIST_URL, brand="old")["results"] == []


def test_the_brand_filter_counts_products_by_name_ignoring_its_own_pick(shelf):
    assert list(brand_counts()) == ["apple", "samsonite"]
    assert brand_counts(brand="apple") == {"apple": (1, True), "samsonite": (2, False)}


def test_the_brand_filter_narrows_the_other_filters(shelf):
    prices = get(FILTERS_URL, brand="apple")["price"]
    assert prices is not None
    assert brand_counts(search="tote") == {"samsonite": (1, False)}


def test_details_show_the_brand_read_fresh(shelf):
    url = reverse("api/v1/:products:product-details", kwargs={"code": "tote"})
    assert APIClient().get(url).json()["brand"] == {"code": "samsonite", "name": "Samsonite"}

    shelf.name = "Samsonite Ltd"
    shelf.save()  # the product instance stays cached
    assert APIClient().get(url).json()["brand"]["name"] == "Samsonite Ltd"

    shelf.is_active = False
    shelf.save()
    assert APIClient().get(url).json()["brand"] is None


def test_a_brand_with_products_cant_be_deleted(shelf):
    from django.db.models import ProtectedError

    with pytest.raises(ProtectedError):
        shelf.delete()
