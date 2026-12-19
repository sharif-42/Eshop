from datetime import timedelta
from decimal import Decimal

import pytest
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APIClient

from carts.models import Cart
from common.dates import shop_today
from orders.constants import OrderStatus
from orders.models import DeliveryOption, Order
from users.models import Address

pytestmark = pytest.mark.django_db

ORDERS_URL = reverse("api/v1/:orders:order-list")


def details_url(uuid):
    return reverse("api/v1/:orders:order-details", kwargs={"uuid": uuid})


def cancel_url(uuid):
    return reverse("api/v1/:orders:order-cancel", kwargs={"uuid": uuid})


def client_for(user):
    client = APIClient()
    client.force_authenticate(user)
    return client


@pytest.fixture
def user_cart(user, cart_factory):
    return cart_factory(user=user)


class TestCheckout:

    def test_checkout_creates_pending_order_with_snapshots_and_empties_cart(
        self, user, user_cart, saved_address, product_factory, price_factory, cart_item_factory
    ):
        priced = product_factory(default_price="100.00", purchase_price="60.00")
        price_factory(product=priced, amount="80.00")
        default_priced = product_factory(default_price="25.50")
        cart_item_factory(cart=user_cart, product=priced, quantity=2)
        cart_item_factory(cart=user_cart, product=default_priced, quantity=1)

        response = client_for(user).post(ORDERS_URL, {"note": "Leave at the door"})

        assert response.status_code == status.HTTP_201_CREATED
        assert response.data["status"] == "pending"
        assert response.data["note"] == "Leave at the door"
        assert response.data["total"] == "185.50000"
        lines = [(i["product_code"], i["product_name"], i["unit_price"], i["quantity"], i["line_total"])
                 for i in response.data["items"]]
        assert lines == [
            (priced.code, priced.name, "80.00000", 2, "160.00000"),
            (default_priced.code, default_priced.name, "25.50000", 1, "25.50000"),
        ]
        assert not user_cart.items.exists()
        # The purchase price is copied for the staff's profit figures, never shown to the customer.
        order = Order.objects.get(uuid=response.data["uuid"])
        assert [item.unit_cost for item in order.items.all()] == [Decimal("60.00"), None]
        assert "unit_cost" not in response.data["items"][0]

    def test_order_keeps_checkout_values_after_product_changes(
        self, user, user_cart, saved_address, product, cart_item_factory
    ):
        cart_item_factory(cart=user_cart, product=product, quantity=1)
        order_uuid = client_for(user).post(ORDERS_URL, {}).data["uuid"]
        original_name = product.name

        product.name = "Renamed"
        product.default_price = Decimal("999.00")
        product.save()

        item = client_for(user).get(details_url(order_uuid)).data["items"][0]
        assert (item["product_name"], item["unit_price"]) == (original_name, "100.00000")

    def test_unavailable_products_fail_checkout_and_change_nothing(
        self, user, user_cart, product_factory, cart_item_factory
    ):
        ok = product_factory()
        inactive = product_factory()
        expired = product_factory()
        for product in (ok, inactive, expired):
            cart_item_factory(cart=user_cart, product=product)
        inactive.is_active = False
        inactive.save()
        expired.valid_until = shop_today() - timedelta(days=1)
        expired.save()

        response = client_for(user).post(ORDERS_URL, {})

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert response.data["error_code"] == "PRODUCTS_NOT_AVAILABLE"
        assert sorted(response.data["errors"]) == sorted([inactive.code, expired.code])
        assert not Order.objects.exists()
        assert user_cart.items.count() == 3

    def test_empty_cart_cannot_be_checked_out(self, user):
        response = client_for(user).post(ORDERS_URL, {})

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert response.data["error_code"] == "CART_EMPTY"

    def test_guest_cart_sent_at_checkout_is_merged_and_ordered(self, user, saved_address, cart, cart_item):
        client = client_for(user)
        client.credentials(HTTP_X_CART_TOKEN=str(cart.token))

        response = client.post(ORDERS_URL, {})

        assert response.status_code == status.HTTP_201_CREATED
        assert [i["product_code"] for i in response.data["items"]] == [cart_item.product.code]
        assert not Cart.objects.filter(pk=cart.pk).exists()


class TestDelivery:

    @pytest.fixture
    def filled_cart(self, user_cart, product_factory, cart_item_factory):
        cart_item_factory(cart=user_cart, product=product_factory(default_price="100.00"), quantity=2)
        return user_cart

    @staticmethod
    def new_address(area):
        return {
            "recipient_name": "New Name", "phone_number": "01911-000000",
            "area": area.code, "address_line": "New line", "postcode": "",
        }

    def test_order_copies_saved_address_and_adds_the_default_delivery_charge(self, user, filled_cart, saved_address, area):
        DeliveryOption.objects.filter(code="standard").update(charge=Decimal("60"))
        order_uuid = client_for(user).post(ORDERS_URL, {}).data["uuid"]

        # Later changes to the saved address, its area or the charge don't touch the order.
        saved_address.recipient_name = "Changed"
        saved_address.save()
        area.name = "Renamed Area"
        area.save()
        DeliveryOption.objects.filter(code="standard").update(charge=Decimal("99"), name="Renamed")

        data = client_for(user).get(details_url(order_uuid)).data
        assert (data["subtotal"], data["delivery_charge"], data["total"]) == ("200.00000", "60.00000", "260.00000")
        assert data["delivery_option"] == {"code": "standard", "name": "Standard delivery"}
        district, division = area.district, area.district.division
        assert data["delivery_address"] == {
            "recipient_name": "Saved Name",
            "phone_number": "+8801811000000",
            "address_line": "Saved line",
            "postcode": "1000",
            "area": {"name": "Test Area", "bn_name": "পরীক্ষা"},
            "district": {"name": district.name, "bn_name": district.bn_name},
            "division": {"name": division.name, "bn_name": division.bn_name},
        }

    @pytest.mark.parametrize("save_as_default", [False, True])
    def test_new_address_is_used_and_saved_only_when_asked(
        self, user, filled_cart, saved_address, area, save_as_default
    ):
        payload = {"address": self.new_address(area), "save_as_default": save_as_default}

        response = client_for(user).post(ORDERS_URL, payload, format="json")

        assert response.status_code == status.HTTP_201_CREATED
        assert response.data["delivery_address"]["recipient_name"] == "New Name"
        assert response.data["delivery_address"]["phone_number"] == "+8801911000000"
        expected_default = "New Name" if save_as_default else "Saved Name"
        assert Address.objects.get(user=user).recipient_name == expected_default

    def test_without_any_address_checkout_fails_and_changes_nothing(self, user, filled_cart):
        response = client_for(user).post(ORDERS_URL, {})

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert response.data["error_code"] == "ADDRESS_REQUIRED"
        assert not Order.objects.exists()
        assert filled_cart.items.count() == 1

    def test_save_as_default_needs_a_new_address(self, user, filled_cart, saved_address):
        response = client_for(user).post(ORDERS_URL, {"save_as_default": True}, format="json")

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert set(response.data["errors"]) == {"save_as_default"}
        assert not Order.objects.exists()


class TestOrderAccess:

    def test_anonymous_requests_are_rejected(self, user, order_factory):
        order = order_factory(user=user)

        for response in (
            APIClient().get(ORDERS_URL),
            APIClient().post(ORDERS_URL, {}),
            APIClient().get(details_url(order.uuid)),
            APIClient().post(cancel_url(order.uuid)),
        ):
            assert response.status_code == status.HTTP_401_UNAUTHORIZED

    def test_list_shows_only_own_orders_newest_first(self, user, other_user, order_factory):
        older = order_factory(user=user)
        newer = order_factory(user=user)
        order_factory(user=other_user)

        response = client_for(user).get(ORDERS_URL)

        assert response.status_code == status.HTTP_200_OK
        assert [o["uuid"] for o in response.data["results"]] == [str(newer.uuid), str(older.uuid)]

    def test_other_users_order_and_malformed_uuid_are_not_found(self, user, other_user, order_factory):
        theirs = order_factory(user=other_user)

        for uuid in (theirs.uuid, "not-a-uuid"):
            response = client_for(user).get(details_url(uuid))
            assert response.status_code == status.HTTP_404_NOT_FOUND
            assert response.data["error_code"] == "ORDER_NOT_FOUND"


class TestCancel:

    def test_pending_order_can_be_cancelled(self, user, order_factory):
        order = order_factory(user=user)

        response = client_for(user).post(cancel_url(order.uuid))

        assert response.status_code == status.HTTP_200_OK
        assert response.data["status"] == "cancelled"

    def test_confirmed_order_cannot_be_cancelled(self, user, order_factory):
        order = order_factory(user=user, status=OrderStatus.CONFIRMED)

        response = client_for(user).post(cancel_url(order.uuid))

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert response.data["error_code"] == "ORDER_NOT_CANCELLABLE"
        order.refresh_from_db()
        assert order.status == OrderStatus.CONFIRMED
