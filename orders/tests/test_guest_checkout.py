import pytest
from django.conf import settings
from django.test import Client
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APIClient
from rest_framework.throttling import ScopedRateThrottle

from orders.constants import OrderStatus
from orders.models import DeliveryOption, Order, OrderStatusChange
from orders.rest_apis.views import GuestCheckoutApiView, GuestOrderCancelApiView
from orders.services import OrderService
from products.tests.factories import default_variant

pytestmark = pytest.mark.django_db

GUEST_URL = reverse("api/v1/:orders:guest-checkout")
ORDERS_URL = reverse("api/v1/:orders:order-list")


def guest_details_url(uuid):
    return reverse("api/v1/:orders:guest-order-details", kwargs={"uuid": uuid})


def guest_cancel_url(uuid):
    return reverse("api/v1/:orders:guest-order-cancel", kwargs={"uuid": uuid})


def guest_client(cart=None):
    client = APIClient()
    if cart is not None:
        client.credentials(HTTP_X_CART_TOKEN=str(cart.token))
    return client


@pytest.fixture
def address(area):
    return {
        "recipient_name": "Guest Name", "phone_number": "01911-000000",
        "area": area.code, "address_line": "Guest line", "postcode": "1207",
    }


@pytest.fixture
def guest_cart(cart_factory, product_factory, cart_item_factory):
    """A guest cart (no user) holding 2 of a tracked product with 5 in stock, ৳100 each."""
    cart = cart_factory()
    cart.product = product_factory(track_stock=True, stock=5, default_price="100.00")
    cart_item_factory(cart=cart, product=cart.product, quantity=2)
    return cart


@pytest.fixture
def guest_order(order_factory):
    return order_factory(user=None, recipient_name="Guest Name", phone_number="+8801911000000")


class TestGuestCheckout:

    def test_places_a_guest_order_takes_stock_empties_the_cart_and_texts_the_order_phone(
        self, guest_cart, address, sms_outbox, django_capture_on_commit_callbacks
    ):
        DeliveryOption.objects.filter(code="standard").update(charge=150)
        with django_capture_on_commit_callbacks(execute=True):
            response = guest_client(guest_cart).post(GUEST_URL, {"address": address, "note": "Call first"}, format="json")

        assert response.status_code == status.HTTP_201_CREATED
        order = Order.objects.get(uuid=response.data["uuid"])
        assert (order.user, order.status, order.note, order.total) == (None, OrderStatus.PENDING, "Call first", 350)
        assert response.data["delivery_address"]["phone_number"] == "+8801911000000"
        assert response.data["can_cancel"] is True
        assert [i["quantity"] for i in response.data["items"]] == [2]
        assert default_variant(guest_cart.product).stock == 3
        assert not guest_cart.items.exists()
        assert OrderStatusChange.objects.get(order=order).changed_by is None
        number = str(order.uuid).split("-")[0].upper()
        assert sms_outbox == [(
            "+8801911000000",
            f"Eshop: আপনার অর্ডার #{number} গ্রহণ করা হয়েছে। মোট ৳350, ক্যাশ অন ডেলিভারি। "
            f"অর্ডার দেখুন: https://shop.test/orders/{order.uuid}",
        )]

    def test_same_response_shape_as_the_account_checkout(self, guest_cart, address, user, cart_factory, cart_item_factory):
        guest = guest_client(guest_cart).post(GUEST_URL, {"address": address}, format="json")
        cart_item_factory(cart=cart_factory(user=user))
        client = APIClient()
        client.force_authenticate(user)
        account = client.post(ORDERS_URL, {"address": address}, format="json")

        assert (guest.status_code, account.status_code) == (201, 201)
        assert guest.data.keys() == account.data.keys()

    def test_a_logged_in_request_still_places_a_guest_order(self, guest_cart, address, user):
        client = guest_client(guest_cart)
        client.force_authenticate(user)

        response = client.post(GUEST_URL, {"address": address}, format="json")

        assert response.status_code == status.HTTP_201_CREATED
        assert Order.objects.get(uuid=response.data["uuid"]).user is None
        assert not user.orders.exists()

    @pytest.mark.parametrize("token", [None, "not-a-uuid", "6b1d3f8e-0000-4000-8000-000000000000"])
    def test_no_token_or_an_unknown_one_is_an_empty_cart(self, address, token):
        client = APIClient()
        if token:
            client.credentials(HTTP_X_CART_TOKEN=token)

        response = client.post(GUEST_URL, {"address": address}, format="json")

        assert (response.status_code, response.data["error_code"]) == (400, "CART_EMPTY")
        assert not Order.objects.exists()

    def test_empty_cart_is_refused(self, cart_factory, address):
        response = guest_client(cart_factory()).post(GUEST_URL, {"address": address}, format="json")

        assert (response.status_code, response.data["error_code"]) == (400, "CART_EMPTY")

    def test_a_user_cart_token_is_not_a_guest_cart(self, user, cart_factory, cart_item_factory, address):
        cart = cart_factory(user=user)
        cart_item_factory(cart=cart)

        response = guest_client(cart).post(GUEST_URL, {"address": address}, format="json")

        assert response.data["error_code"] == "CART_EMPTY"
        assert cart.items.exists()

    def test_address_is_required_and_validated(self, guest_cart, address):
        missing = guest_client(guest_cart).post(GUEST_URL, {}, format="json")
        bad_phone = guest_client(guest_cart).post(
            GUEST_URL, {"address": {**address, "phone_number": "123"}}, format="json")

        assert (missing.status_code, missing.data["error_code"]) == (400, "INVALID_INPUT")
        assert (bad_phone.status_code, bad_phone.data["error_code"]) == (400, "INVALID_INPUT")
        assert not Order.objects.exists()
        assert guest_cart.items.count() == 1

    def test_not_enough_stock_fails_and_changes_nothing(self, guest_cart, address):
        variant = default_variant(guest_cart.product)
        variant.stock = 1
        variant.save()

        response = guest_client(guest_cart).post(GUEST_URL, {"address": address}, format="json")

        assert (response.status_code, response.data["error_code"]) == (400, "INSUFFICIENT_STOCK")
        assert response.data["errors"][0]["available"] == 1
        assert not Order.objects.exists()

    def test_delivery_option_that_does_not_serve_the_address_is_refused(self, guest_cart, address):
        response = guest_client(guest_cart).post(
            GUEST_URL, {"address": address, "delivery_option": "missing"}, format="json")

        assert (response.status_code, response.data["error_code"]) == (400, "DELIVERY_OPTION_NOT_AVAILABLE")
        assert [o["code"] for o in response.data["errors"]] == ["standard"]

    def test_guest_endpoints_are_throttled_per_ip(self, monkeypatch, address):
        assert (GuestCheckoutApiView.throttle_scope, GuestOrderCancelApiView.throttle_scope) == (
            "guest_checkout", "guest_cancel")
        rates = settings.REST_FRAMEWORK["DEFAULT_THROTTLE_RATES"]
        assert {"guest_checkout", "guest_cancel"} <= rates.keys()
        monkeypatch.setitem(ScopedRateThrottle.THROTTLE_RATES, "guest_checkout", "2/hour")

        codes = [APIClient().post(GUEST_URL, {"address": address}, format="json").status_code for _ in range(3)]

        assert codes == [400, 400, 429]


class TestGuestOrderAccess:

    def test_guest_order_is_found_by_its_uuid(self, guest_order):
        response = APIClient().get(guest_details_url(guest_order.uuid))

        assert response.status_code == status.HTTP_200_OK
        assert (response.data["uuid"], response.data["can_cancel"]) == (str(guest_order.uuid), True)

    def test_an_account_order_or_a_malformed_uuid_is_not_found(self, user, order_factory):
        account_order = order_factory(user=user)

        for uuid in (account_order.uuid, "not-a-uuid"):
            response = APIClient().get(guest_details_url(uuid))
            assert (response.status_code, response.data["error_code"]) == (404, "ORDER_NOT_FOUND")
        cancel = APIClient().post(guest_cancel_url(account_order.uuid))
        assert (cancel.status_code, cancel.data["error_code"]) == (404, "ORDER_NOT_FOUND")
        account_order.refresh_from_db()
        assert account_order.status == OrderStatus.PENDING

    def test_account_endpoints_never_show_guest_orders(self, user, guest_order):
        client = APIClient()
        client.force_authenticate(user)

        assert client.get(ORDERS_URL).data["count"] == 0
        assert client.get(reverse("api/v1/:orders:order-details", kwargs={"uuid": guest_order.uuid})).status_code == 404


class TestGuestCancel:

    def test_pending_guest_order_is_cancelled_and_its_stock_returned(
        self, guest_cart, address, sms_outbox, django_capture_on_commit_callbacks
    ):
        uuid = guest_client(guest_cart).post(GUEST_URL, {"address": address}, format="json").data["uuid"]
        with django_capture_on_commit_callbacks(execute=True):
            response = APIClient().post(guest_cancel_url(uuid))

        assert response.status_code == status.HTTP_200_OK
        assert (response.data["status"], response.data["can_cancel"]) == ("cancelled", False)
        assert default_variant(guest_cart.product).stock == 5
        assert OrderStatusChange.objects.get(order__uuid=uuid, status="cancelled").changed_by is None
        assert [phone for phone, _ in sms_outbox] == ["+8801911000000"]

    def test_confirmed_guest_order_cannot_be_cancelled(self, guest_order):
        guest_order.status = OrderStatus.CONFIRMED
        guest_order.save()

        response = APIClient().post(guest_cancel_url(guest_order.uuid))

        assert (response.status_code, response.data["error_code"]) == (400, "ORDER_NOT_CANCELLABLE")
        assert response.data["errors"] == {"status": "confirmed"}


def test_delivered_guest_order_texts_the_order_link_not_a_review_link(
    guest_order, sms_outbox, django_capture_on_commit_callbacks
):
    guest_order.status = OrderStatus.SHIPPED
    guest_order.save()
    with django_capture_on_commit_callbacks(execute=True):
        OrderService().change_status(guest_order, OrderStatus.DELIVERED, None)

    (phone, text), = sms_outbox
    assert phone == "+8801911000000"
    assert text.endswith(f"ধন্যবাদ! অর্ডার দেখুন: https://shop.test/orders/{guest_order.uuid}")


def test_admin_lists_and_opens_a_guest_order(django_user_model, guest_order):
    client = Client()
    client.force_login(django_user_model.objects.create_superuser("01799999996", "Admin-Pass-42"))

    listing = client.get("/admin/orders/order/")
    page = client.get(f"/admin/orders/order/{guest_order.pk}/change/")

    assert (listing.status_code, page.status_code) == (200, 200)
    assert "Guest: Guest Name +8801911000000" in listing.content.decode()
