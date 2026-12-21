from datetime import timedelta

import pytest
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APIClient

from common.dates import shop_today
from prices.tests.factories import PriceFactory
from wishlists.models import WishlistItem
from wishlists.services import WishlistService

pytestmark = pytest.mark.django_db

WISHLIST_URL = reverse("api/v1/:wishlists:wishlist")
PRODUCT_LIST_URL = reverse("api/v1/:products:product-list")


def item_url(code):
    return reverse("api/v1/:wishlists:wishlist-item", kwargs={"product_code": code})


def client_for(user):
    client = APIClient()
    client.force_authenticate(user)
    return client


def test_save_list_and_remove_are_safe_to_repeat(user, product_factory):
    first, second = product_factory.create(code="first"), product_factory.create(code="second", track_stock=True, stock=0)
    client = client_for(user)

    assert client.post(WISHLIST_URL, {"product_code": "first"}).status_code == status.HTTP_201_CREATED
    assert client.post(WISHLIST_URL, {"product_code": "second"}).status_code == status.HTTP_201_CREATED  # out of stock is fine
    assert client.post(WISHLIST_URL, {"product_code": "first"}).status_code == status.HTTP_200_OK

    items = client.get(WISHLIST_URL).data["results"]
    assert [i["product"]["code"] for i in items] == ["second", "first"]  # last saved first
    assert all(i["added_at"] and i["product"]["in_wishlist"] for i in items)
    assert items[0]["product"]["price"] == "100.00000" and items[0]["product"]["in_stock"] is False

    assert client.delete(item_url("first")).status_code == status.HTTP_204_NO_CONTENT
    assert client.delete(item_url("first")).status_code == status.HTTP_204_NO_CONTENT
    assert [i["product"]["code"] for i in client.get(WISHLIST_URL).data["results"]] == ["second"]


def test_guests_need_to_log_in():
    assert APIClient().get(WISHLIST_URL).status_code == status.HTTP_401_UNAUTHORIZED
    assert APIClient().post(WISHLIST_URL, {"product_code": "x"}).status_code == status.HTTP_401_UNAUTHORIZED


@pytest.mark.parametrize("code, expected", [
    ("nowhere", (status.HTTP_404_NOT_FOUND, "PRODUCT_NOT_FOUND")),
    ("off", (status.HTTP_400_BAD_REQUEST, "PRODUCT_NOT_AVAILABLE")),
])
def test_unknown_or_unavailable_products_are_refused(user, product_factory, code, expected):
    product_factory.create(code="off", is_active=False)

    response = client_for(user).post(WISHLIST_URL, {"product_code": code})

    assert (response.status_code, response.data["error_code"]) == expected
    assert not WishlistItem.objects.exists()


def test_a_product_taken_off_sale_is_left_out_but_stays_saved(user, product_factory):
    product = product_factory.create(code="seasonal")
    client_for(user).post(WISHLIST_URL, {"product_code": "seasonal"})
    product.valid_until = shop_today() - timedelta(days=1)
    product.save()

    assert client_for(user).get(WISHLIST_URL).data["count"] == 0
    assert WishlistItem.objects.filter(user=user, product=product).exists()


def test_full_wishlist_is_refused(user, product_factory, monkeypatch):
    monkeypatch.setattr("wishlists.services.wishlist_service.WISHLIST_LIMIT", 1)
    product_factory.create(code="a")
    product_factory.create(code="b")
    client = client_for(user)
    client.post(WISHLIST_URL, {"product_code": "a"})

    response = client.post(WISHLIST_URL, {"product_code": "b"})

    assert (response.status_code, response.data["error_code"]) == (status.HTTP_400_BAD_REQUEST, "WISHLIST_FULL")


def test_products_show_in_wishlist_for_the_user_only(user, product_factory, django_user_model):
    saved, other = product_factory.create(code="saved"), product_factory.create(code="other")
    WishlistService().add(user, "saved")
    detail = reverse("api/v1/:products:product-details", kwargs={"code": "saved"})

    mine = {p["code"]: p["in_wishlist"] for p in client_for(user).get(PRODUCT_LIST_URL).data["results"]}
    guest = {p["code"]: p["in_wishlist"] for p in APIClient().get(PRODUCT_LIST_URL).data["results"]}
    stranger = django_user_model.objects.create_user(phone_number="01711000022", password="x")

    assert mine == {"saved": True, "other": False}
    assert guest == {"saved": False, "other": False}
    assert client_for(user).get(detail).data["in_wishlist"] is True
    assert client_for(stranger).get(detail).data["in_wishlist"] is False


def test_wishlist_items_show_the_regular_price_during_a_sale(user, product_factory):
    product = product_factory.create(code="on-sale")
    PriceFactory.create(product=product, amount="80.00")
    client = client_for(user)
    client.post(WISHLIST_URL, {"product_code": "on-sale"})

    item = client.get(WISHLIST_URL).data["results"][0]["product"]

    assert (item["price"], item["regular_price"]) == ("80.00000", "100.00000")
