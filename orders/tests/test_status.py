import pytest
from django.test import Client
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APIClient

from orders.constants import OrderStatus, PaymentStatus
from orders.models import Order, OrderStatusChange
from orders.services import OrderService

pytestmark = pytest.mark.django_db

ORDERS_URL = reverse("api/v1/:orders:order-list")
CHANGELIST = "/admin/orders/order/"


def client_for(user):
    client = APIClient()
    client.force_authenticate(user)
    return client


def history(order):
    return list(OrderStatusChange.objects.filter(order=order).values_list("status", "changed_by__phone_number", "note"))


@pytest.fixture
def staff(django_user_model):
    return django_user_model.objects.create_superuser("01799999994", "Admin-Pass-42")


@pytest.fixture
def admin(staff):
    client = Client()
    client.force_login(staff)
    return client


@pytest.fixture
def placed_order(user, saved_address, cart_factory, cart_item_factory, product_factory):
    """An order placed through checkout, so it has its first history row."""
    cart_item_factory(cart=cart_factory(user=user), product=product_factory(), quantity=1)
    return Order.objects.get(uuid=client_for(user).post(ORDERS_URL, {}).data["uuid"])


def run_action(admin, action, orders, **fields):
    return admin.post(CHANGELIST, {"action": action, "_selected_action": [o.pk for o in orders], **fields}, follow=True)


class TestStatusRules:

    @pytest.mark.parametrize("path, refused", [
        ([OrderStatus.CONFIRMED, OrderStatus.SHIPPED, OrderStatus.DELIVERED], OrderStatus.PENDING),
        ([OrderStatus.CONFIRMED], OrderStatus.DELIVERED),          # can't skip shipping
        ([OrderStatus.CONFIRMED, OrderStatus.SHIPPED], OrderStatus.CANCELLED),  # too late to cancel
        ([OrderStatus.CANCELLED], OrderStatus.CONFIRMED),          # cancelled is final
    ])
    def test_only_forward_steps_are_allowed(self, placed_order, staff, path, refused):
        service = OrderService()
        for step in path:
            service.change_status(placed_order, step, staff)

        with pytest.raises(Exception) as error:
            service.change_status(placed_order, refused, staff)

        assert error.value.default_code == "INVALID_STATUS_CHANGE"
        placed_order.refresh_from_db()
        assert placed_order.status == path[-1]
        assert [row[0] for row in history(placed_order)] == ["pending", *path]


class TestAdminActions:

    def test_bulk_confirm_changes_the_valid_orders_and_reports_the_rest(self, admin, staff, placed_order, order_factory, user):
        cancelled = order_factory(user=user, status=OrderStatus.CANCELLED)

        response = run_action(admin, "confirm_orders", [placed_order, cancelled])

        placed_order.refresh_from_db()
        cancelled.refresh_from_db()
        assert (placed_order.status, cancelled.status) == (OrderStatus.CONFIRMED, OrderStatus.CANCELLED)
        assert history(placed_order)[-1] == ("confirmed", staff.phone_number, "")
        texts = [str(m) for m in response.context["messages"]]
        assert "1 order(s) confirmed." in texts
        assert any(t.startswith("Skipped 1") and str(cancelled.uuid)[:8] in t for t in texts)

    def test_ship_stores_courier_details_and_tracking_needs_a_single_order(self, admin, staff, placed_order, order_factory, user):
        other = order_factory(user=user, status=OrderStatus.CONFIRMED)
        OrderService().change_status(placed_order, OrderStatus.CONFIRMED, staff)

        run_action(admin, "ship_orders", [placed_order, other], courier_name="Pathao", tracking_number="PX-1")
        other.refresh_from_db()
        assert other.status == OrderStatus.CONFIRMED  # refused: one tracking number for two orders

        run_action(admin, "ship_orders", [placed_order], courier_name="Pathao", tracking_number="PX-1")
        placed_order.refresh_from_db()
        assert (placed_order.status, placed_order.courier_name, placed_order.tracking_number) == (
            OrderStatus.SHIPPED, "Pathao", "PX-1",
        )

    def test_delivering_a_cash_on_delivery_order_marks_it_paid(self, admin, staff, placed_order):
        service = OrderService()
        service.change_status(placed_order, OrderStatus.CONFIRMED, staff)
        service.change_status(placed_order, OrderStatus.SHIPPED, staff)
        assert placed_order.payment_status == PaymentStatus.UNPAID

        run_action(admin, "deliver_orders", [placed_order])

        placed_order.refresh_from_db()
        assert (placed_order.status, placed_order.payment_status) == (OrderStatus.DELIVERED, PaymentStatus.PAID)
        assert placed_order.paid_at is not None

    def test_cancel_with_reason_and_status_is_never_editable_on_the_form(self, admin, staff, placed_order):
        url = f"/admin/orders/order/{placed_order.pk}/change/"
        inline = {
            "items-TOTAL_FORMS": 1, "items-INITIAL_FORMS": 1, "items-0-id": placed_order.items.get().pk,
            "items-0-order": placed_order.pk, "status_changes-TOTAL_FORMS": 1, "status_changes-INITIAL_FORMS": 1,
            "status_changes-0-id": placed_order.status_changes.get().pk, "status_changes-0-order": placed_order.pk,
        }
        admin.post(url, {"status": OrderStatus.DELIVERED, "note": "", **inline})
        placed_order.refresh_from_db()
        assert placed_order.status == OrderStatus.PENDING

        run_action(admin, "cancel_orders", [placed_order], reason="Customer asked by phone")

        placed_order.refresh_from_db()
        assert (placed_order.status, placed_order.cancellation_reason) == (OrderStatus.CANCELLED, "Customer asked by phone")
        assert (placed_order.payment_status, placed_order.paid_at) == (PaymentStatus.UNPAID, None)
        assert history(placed_order)[-1] == ("cancelled", staff.phone_number, "Customer asked by phone")


class TestCustomerView:

    def test_detail_shows_the_timeline_courier_and_whether_it_can_be_cancelled(self, user, staff, placed_order):
        details = reverse("api/v1/:orders:order-details", kwargs={"uuid": placed_order.uuid})
        data = client_for(user).get(details).data
        assert ([e["status"] for e in data["timeline"]], data["can_cancel"]) == (["pending"], True)

        service = OrderService()
        service.change_status(placed_order, OrderStatus.CONFIRMED, staff)
        service.change_status(placed_order, OrderStatus.SHIPPED, staff, courier_name="Pathao", tracking_number="PX-9")
        data = client_for(user).get(details).data

        assert [e["status"] for e in data["timeline"]] == ["pending", "confirmed", "shipped"]
        assert all(e["at"] for e in data["timeline"])
        assert (data["courier_name"], data["tracking_number"], data["can_cancel"]) == ("Pathao", "PX-9", False)
        cancel = client_for(user).post(reverse("api/v1/:orders:order-cancel", kwargs={"uuid": placed_order.uuid}))
        assert (cancel.status_code, cancel.data["error_code"]) == (status.HTTP_400_BAD_REQUEST, "ORDER_NOT_CANCELLABLE")
        assert cancel.data["errors"] == {"status": "shipped"}

    def test_customer_cancel_is_recorded_as_the_customer(self, user, placed_order):
        client_for(user).post(reverse("api/v1/:orders:order-cancel", kwargs={"uuid": placed_order.uuid}))

        assert history(placed_order)[-1] == ("cancelled", user.phone_number, "")
