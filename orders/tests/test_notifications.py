import pytest
from django.test import Client
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APIClient

from notifications.backends import SmsSendError
from notifications.models import SmsMessage
from orders.constants import OrderStatus
from carts.models import Cart
from orders.models import DeliveryOption, Order
from orders.services import OrderService

pytestmark = pytest.mark.django_db

ORDERS_URL = reverse("api/v1/:orders:order-list")


def client_for(user):
    client = APIClient()
    client.force_authenticate(user)
    return client


@pytest.fixture
def staff(django_user_model):
    return django_user_model.objects.create_superuser("01799999995", "Admin-Pass-42")


@pytest.fixture
def checkout(user, saved_address, cart_item_factory, product_factory, django_capture_on_commit_callbacks):
    """Place an order through the API (৳439 + ৳150 delivery), running its after-commit callbacks."""
    DeliveryOption.objects.filter(code="standard").update(charge=150)

    def _checkout():
        cart, _ = Cart.objects.get_or_create(user=user)
        cart_item_factory(cart=cart, product=product_factory(default_price="439.00"), quantity=1)
        with django_capture_on_commit_callbacks(execute=True):
            response = client_for(user).post(ORDERS_URL, {})
        return response
    return _checkout


def test_each_step_texts_the_customer_in_bangla(user, staff, checkout, sms_outbox, django_capture_on_commit_callbacks):
    order = Order.objects.get(uuid=checkout().data["uuid"])
    number = str(order.uuid).split("-")[0].upper()
    service = OrderService()
    with django_capture_on_commit_callbacks(execute=True):
        service.change_status(order, OrderStatus.CONFIRMED, staff)
    with django_capture_on_commit_callbacks(execute=True):
        service.change_status(order, OrderStatus.SHIPPED, staff, courier_name="Pathao", tracking_number="PX-9")
    with django_capture_on_commit_callbacks(execute=True):
        service.change_status(order, OrderStatus.DELIVERED, staff)

    assert [phone for phone, _ in sms_outbox] == ["+8801711000002"] * 4  # the account's phone
    texts = [text for _, text in sms_outbox]
    assert texts[0] == f"Eshop: আপনার অর্ডার #{number} গ্রহণ করা হয়েছে। মোট ৳589, ক্যাশ অন ডেলিভারি।"
    assert texts[1] == f"Eshop: অর্ডার #{number} নিশ্চিত হয়েছে। শীঘ্রই পাঠানো হবে।"
    assert texts[2] == f"Eshop: অর্ডার #{number} পাঠানো হয়েছে। কুরিয়ার: Pathao, ট্র্যাকিং: PX-9।"
    assert texts[3] == f"Eshop: অর্ডার #{number} ডেলিভারি হয়েছে। ধন্যবাদ! রিভিউ দিন: https://shop.test/orders/{order.uuid}"
    assert list(SmsMessage.objects.order_by("id").values_list("kind", "order_id")) == [
        ("order_placed", order.pk), ("order_confirmed", order.pk), ("order_shipped", order.pk), ("order_delivered", order.pk),
    ]


def test_customer_cancel_texts_and_optional_parts_are_left_out(user, staff, checkout, sms_outbox, settings,
                                                               django_capture_on_commit_callbacks):
    settings.STOREFRONT_URL = ""
    first = Order.objects.get(uuid=checkout().data["uuid"])
    second = Order.objects.get(uuid=checkout().data["uuid"])
    service = OrderService()
    with django_capture_on_commit_callbacks(execute=True):
        client_for(user).post(reverse("api/v1/:orders:order-cancel", kwargs={"uuid": first.uuid}))
    for step in (OrderStatus.CONFIRMED, OrderStatus.SHIPPED, OrderStatus.DELIVERED):
        with django_capture_on_commit_callbacks(execute=True):
            service.change_status(second, step, staff)

    texts = [text for _, text in sms_outbox]
    assert texts[2].endswith("বাতিল করা হয়েছে।")
    assert texts[4].endswith("পাঠানো হয়েছে।")        # no courier details
    assert texts[5].endswith("ডেলিভারি হয়েছে। ধন্যবাদ!")  # no storefront link


def test_failed_checkout_sends_nothing(user, saved_address, cart_factory, sms_outbox, django_capture_on_commit_callbacks):
    cart_factory(user=user)  # empty cart

    with django_capture_on_commit_callbacks(execute=True):
        response = client_for(user).post(ORDERS_URL, {})

    assert response.data["error_code"] == "CART_EMPTY"
    assert sms_outbox == [] and not SmsMessage.objects.exists()


def test_provider_failure_is_logged_and_the_order_still_goes_through(checkout, sms_outbox, monkeypatch):
    def broken(self, phone, text):
        raise SmsSendError("provider down")
    monkeypatch.setattr("notifications.backends.LocmemSmsBackend.send", broken)

    response = checkout()

    assert response.status_code == status.HTTP_201_CREATED
    logged = SmsMessage.objects.get()
    assert (logged.status, logged.error) == ("failed", "provider down")


def test_admin_bulk_action_texts_each_changed_order(user, staff, checkout, sms_outbox, django_capture_on_commit_callbacks):
    orders = [Order.objects.get(uuid=checkout().data["uuid"]) for _ in range(2)]
    sms_outbox.clear()
    admin = Client()
    admin.force_login(staff)

    with django_capture_on_commit_callbacks(execute=True):
        admin.post("/admin/orders/order/", {"action": "confirm_orders", "_selected_action": [o.pk for o in orders]})

    assert len(sms_outbox) == 2 and all("নিশ্চিত হয়েছে" in text for _, text in sms_outbox)
