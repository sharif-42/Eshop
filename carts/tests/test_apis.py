from datetime import timedelta
from uuid import uuid4

import pytest
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APIClient

from carts.models import Cart
from common.dates import shop_today

pytestmark = pytest.mark.django_db

CART_URL = reverse("api/v1/:carts:cart-details")
ITEMS_URL = reverse("api/v1/:carts:cart-items")


def item_url(product_code):
    return reverse("api/v1/:carts:cart-item", kwargs={"variant_code": product_code})


def guest(token=None):
    client = APIClient()
    if token:
        client.credentials(HTTP_X_CART_TOKEN=str(token))
    return client


class TestGuestCart:

    def test_first_add_creates_cart_and_token_then_same_product_increases_quantity(self, product):
        response = guest().post(ITEMS_URL, {"product_code": product.code, "quantity": 2})

        assert response.status_code == status.HTTP_201_CREATED
        token = response.data["cart_token"]
        assert Cart.objects.filter(token=token, user__isnull=True).exists()

        response = guest(token).post(ITEMS_URL, {"product_code": product.code, "quantity": 3})

        assert response.status_code == status.HTTP_201_CREATED
        assert response.data["cart_token"] == token
        assert [item["quantity"] for item in response.data["items"]] == [5]

    def test_viewing_without_token_returns_empty_cart_and_saves_nothing(self):
        response = guest().get(CART_URL)

        assert response.status_code == status.HTTP_200_OK
        assert response.data == {"cart_token": None, "items": [], "total": "0.00000", "savings": "0.00000", "delivery_charge": "0.00000"}
        assert not Cart.objects.exists()

    def test_unknown_or_expired_token(self, cart, product, expire):
        expire(cart)

        for token in (uuid4(), cart.token, "not-a-uuid"):
            response = guest(token).get(CART_URL)
            assert response.status_code == status.HTTP_404_NOT_FOUND
            assert response.data["error_code"] == "CART_NOT_FOUND"

        response = guest(cart.token).post(ITEMS_URL, {"product_code": product.code, "quantity": 1})

        assert response.status_code == status.HTTP_201_CREATED
        assert response.data["cart_token"] != str(cart.token)

    def test_clear_empties_the_cart(self, cart, cart_item_factory):
        cart_item_factory.create_batch(2, cart=cart)

        response = guest(cart.token).delete(CART_URL)

        assert response.status_code == status.HTTP_200_OK
        assert response.data["items"] == []
        assert response.data["cart_token"] == str(cart.token)


class TestCartItemErrors:

    def test_unavailable_and_unknown_products_cannot_be_added(self, product_factory):
        today = shop_today()
        unavailable = [
            product_factory(is_active=False),
            product_factory(valid_until=today - timedelta(days=1)),
            product_factory(valid_from=today + timedelta(days=1), valid_until=today + timedelta(days=2)),
        ]

        for product in unavailable:
            response = guest().post(ITEMS_URL, {"product_code": product.code, "quantity": 1})
            assert response.status_code == status.HTTP_400_BAD_REQUEST
            assert response.data["error_code"] == "PRODUCT_NOT_AVAILABLE"

        response = guest().post(ITEMS_URL, {"product_code": "missing", "quantity": 1})
        assert response.status_code == status.HTTP_404_NOT_FOUND
        assert response.data["error_code"] == "PRODUCT_NOT_FOUND"

        assert not Cart.objects.exists()

    def test_quantity_must_be_at_least_one(self, cart_item):
        client = guest(cart_item.cart.token)

        add = client.post(ITEMS_URL, {"product_code": cart_item.product.code, "quantity": 0})
        update = client.patch(item_url(cart_item.product.code), {"quantity": 0})

        for response in (add, update):
            assert response.status_code == status.HTTP_400_BAD_REQUEST
            assert response.data["error_code"] == "INVALID_INPUT"

    def test_changing_a_product_not_in_the_cart(self, cart, product):
        client = guest(cart.token)

        update = client.patch(item_url(product.code), {"quantity": 2})
        remove = client.delete(item_url(product.code))

        for response in (update, remove):
            assert response.status_code == status.HTTP_404_NOT_FOUND
            assert response.data["error_code"] == "CART_ITEM_NOT_FOUND"


class TestCartPricing:

    def test_prices_line_totals_and_total(self, cart, product_factory, price_factory, cart_item_factory):
        priced = product_factory(default_price="100.00")
        price_factory(product=priced, amount="80.00")
        default_priced = product_factory(default_price="25.50")
        gone = product_factory(default_price="10.00")
        cart_item_factory(cart=cart, product=priced, quantity=2)
        cart_item_factory(cart=cart, product=default_priced, quantity=1)
        cart_item_factory(cart=cart, product=gone, quantity=3)
        gone.is_active = False
        gone.save()

        response = guest(cart.token).get(CART_URL)

        lines = {item["product"]["code"]: item for item in response.data["items"]}
        assert (lines[priced.code]["price"], lines[priced.code]["line_total"]) == ("80.00000", "160.00000")
        assert (lines[default_priced.code]["price"], lines[default_priced.code]["line_total"]) == ("25.50000", "25.50000")
        assert lines[gone.code]["available"] is False
        assert lines[gone.code]["line_total"] == "30.00000"
        assert response.data["total"] == "185.50000"

    def test_regular_price_and_savings(self, cart, product_factory, price_factory, cart_item_factory):
        on_sale = product_factory(default_price="100.00")
        price_factory(product=on_sale, amount="80.00")
        dearer = product_factory(default_price="50.00")
        price_factory(product=dearer, amount="60.00")  # a set price above the usual one is no sale
        plain = product_factory(default_price="25.50")
        gone = product_factory(default_price="10.00")
        price_factory(product=gone, amount="5.00")
        cart_item_factory(cart=cart, product=on_sale, quantity=3)
        cart_item_factory(cart=cart, product=dearer, quantity=1)
        cart_item_factory(cart=cart, product=plain, quantity=2)
        cart_item_factory(cart=cart, product=gone, quantity=4)
        gone.is_active = False
        gone.save()

        response = guest(cart.token).get(CART_URL)

        regular = {item["product"]["code"]: item["regular_price"] for item in response.data["items"]}
        assert regular == {on_sale.code: "100.00000", dearer.code: None, plain.code: None, gone.code: "10.00000"}
        assert response.data["savings"] == "60.00000"  # (100 - 80) x 3; the unavailable line is left out

    def test_savings_is_zero_without_a_sale(self, cart, cart_item_factory):
        cart_item_factory(cart=cart, quantity=2)

        assert guest(cart.token).get(CART_URL).data["savings"] == "0.00000"
        assert guest().get(CART_URL).data["savings"] == "0.00000"  # no cart at all


class TestUserCart:

    def test_guest_cart_merges_into_user_cart_and_token_stops_working(self, user, cart, cart_item_factory):
        guest_item = cart_item_factory(cart=cart, quantity=4)
        client = APIClient()
        client.force_authenticate(user)
        client.credentials(HTTP_X_CART_TOKEN=str(cart.token))

        response = client.get(CART_URL)

        assert response.status_code == status.HTTP_200_OK
        assert response.data["cart_token"] is None
        assert [(i["product"]["code"], i["quantity"]) for i in response.data["items"]] == [(guest_item.product.code, 4)]
        assert guest(cart.token).get(CART_URL).status_code == status.HTTP_404_NOT_FOUND

    def test_guest_token_cannot_reach_a_user_cart(self, user, cart_factory, cart_item_factory):
        user_cart = cart_factory(user=user)
        cart_item_factory(cart=user_cart)

        response = guest(user_cart.token).get(CART_URL)

        assert response.status_code == status.HTTP_404_NOT_FOUND
        assert response.data["error_code"] == "CART_NOT_FOUND"


def test_cart_items_show_the_product_images(cart, cart_item_factory, product_image_factory):
    item = cart_item_factory.create(cart=cart)
    product_image_factory.create(product=item.product, alt_text="Front", image__filename="front.png")

    data = guest(cart.token).get(CART_URL).data

    assert data["items"][0]["product"]["images"] == [
        {"url": f"http://testserver/media/products/{item.product.code}/front.webp", "alt": "Front", "option": None}
    ]
