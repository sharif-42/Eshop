from decimal import Decimal

import pytest
from django.urls import reverse

from notifications.backends import outbox
from orders.constants import OrderStatus
from orders.models import OrderStatusChange
from orders.tests.factories import OrderFactory, OrderItemFactory
from products.tests.factories import ProductFactory
from reviews.models import Review

pytestmark = pytest.mark.django_db


def url(name, **kwargs):
    return reverse(f"dashboard:{name}", kwargs=kwargs)


@pytest.fixture
def customer(make_user):
    return make_user("01722222222", first_name="Karim", last_name="Uddin")


@pytest.fixture
def order(customer):
    order = OrderFactory(user=customer, recipient_name="Karim Uddin", phone_number="+8801722222222")
    OrderItemFactory(order=order)
    return order


class TestOrders:
    def test_list_finds_an_order_by_its_number_or_phone(self, staff_client, order, make_user, htmx):
        other = OrderFactory(user=make_user("01900000000"), recipient_name="Someone else",
                             phone_number="+8801900000000")

        def found(search):
            page = staff_client.get(url("order-list"), {"search": search}, **htmx).context["page"]
            return [o.pk for o in page]

        assert found(f"#{str(order.uuid)[:8].upper()}") == [order.pk]
        assert found("01722-222222") == [order.pk]
        assert found("someone") == [other.pk]

    def test_ship_stores_the_courier_writes_the_timeline_and_texts_the_customer(
            self, staff, staff_client, order, django_capture_on_commit_callbacks):
        order.status = OrderStatus.CONFIRMED
        order.save()
        with django_capture_on_commit_callbacks(execute=True):
            response = staff_client.post(url("order-status", uuid=order.uuid, status="shipped"),
                                         {"shipped-courier_name": "Pathao", "shipped-tracking_number": "PX-1"})

        order.refresh_from_db()
        assert response["Location"] == url("order-detail", uuid=order.uuid)
        assert (order.status, order.courier_name, order.tracking_number) == ("shipped", "Pathao", "PX-1")
        assert OrderStatusChange.objects.filter(order=order, status="shipped", changed_by=staff).exists()
        assert len(outbox) == 1

    def test_order_page_shows_sales_and_profit_from_the_costs_copied_at_checkout(self, staff_client, customer):
        order = OrderFactory(user=customer, subtotal=Decimal("1300"), delivery_charge=Decimal("60"))
        OrderItemFactory(order=order, unit_price=Decimal("500"), unit_cost=Decimal("400"), quantity=2,
                         line_total=Decimal("1000"))
        OrderItemFactory(order=order, unit_price=Decimal("300"), unit_cost=None, line_total=Decimal("300"))

        profit = staff_client.get(url("order-detail", uuid=order.uuid)).context["profit"]

        assert (profit["sales"], profit["cost"], profit["profit"], profit["percent"], profit["missing"]) == (
            Decimal("1300"), Decimal("800"), Decimal("200.00"), Decimal("20.0"), 1)

    def test_cancel_needs_a_reason(self, staff_client, order):
        response = staff_client.post(url("order-status", uuid=order.uuid, status="cancelled"), {"cancelled-note": ""})
        order.refresh_from_db()
        assert order.status == "pending"
        assert response.context["open_dialog"] == "cancelled"

        staff_client.post(url("order-status", uuid=order.uuid, status="cancelled"),
                          {"cancelled-note": "Customer asked by phone"})
        order.refresh_from_db()
        assert (order.status, order.cancellation_reason) == ("cancelled", "Customer asked by phone")

    def test_a_move_the_order_can_no_longer_make_is_refused_with_a_message(self, staff_client, order):
        order.status = OrderStatus.DELIVERED
        order.save()
        response = staff_client.post(url("order-status", uuid=order.uuid, status="cancelled"),
                                     {"cancelled-note": "Too late"}, follow=True)
        order.refresh_from_db()
        assert order.status == "delivered"
        assert "the order is delivered now" in response.content.decode()


class TestGuestOrders:
    @pytest.fixture
    def guest_order(self):
        order = OrderFactory(user=None, recipient_name="Guest Buyer", phone_number="+8801933333333")
        OrderFactory(user=None)  # a guest order without recipient details still renders
        OrderStatusChange.objects.create(order=order, status=OrderStatus.PENDING)
        OrderItemFactory(order=order)
        return order

    def test_pages_show_a_guest_order_as_guest_with_its_recipient(self, staff_client, guest_order, customer, htmx):
        home = staff_client.get(reverse("dashboard:home"))
        listing = staff_client.get(url("order-list"))
        page = staff_client.get(url("order-detail", uuid=guest_order.uuid))
        customers = staff_client.get(url("customer-list"))

        assert all(r.status_code == 200 for r in (home, listing, page, customers))
        for response in (home, listing, page):
            assert "Guest Buyer" in response.content.decode()
        for response in (home, listing):
            assert '<span class="muted">Guest</span>' in response.content.decode()
        assert "Guest <span class=\"muted\">(no account)</span>" in page.content.decode()
        assert "+8801933333333" in page.content.decode()
        assert "by the guest" in page.content.decode()
        found = staff_client.get(url("order-list"), {"search": "01933333333"}, **htmx).context["page"]
        assert [o.pk for o in found] == [guest_order.pk]

    def test_staff_can_move_a_guest_order_and_the_guest_is_texted(
            self, staff_client, guest_order, django_capture_on_commit_callbacks):
        with django_capture_on_commit_callbacks(execute=True):
            response = staff_client.post(url("order-status", uuid=guest_order.uuid, status="confirmed"))

        guest_order.refresh_from_db()
        assert (response.status_code, guest_order.status) == (302, OrderStatus.CONFIRMED)
        assert [phone for phone, _ in outbox] == ["+8801933333333"]


class TestCustomers:
    def test_block_and_unblock_a_customer(self, staff_client, customer):
        staff_client.post(url("customer-block", pk=customer.pk), {"blocked": "1"})
        customer.refresh_from_db()
        assert customer.is_blocked

        staff_client.post(url("customer-block", pk=customer.pk), {"blocked": "0"})
        customer.refresh_from_db()
        assert not customer.is_blocked

    def test_staff_accounts_cannot_be_blocked_here(self, staff_client, make_user):
        colleague = make_user("01733333333", is_staff=True)
        response = staff_client.post(url("customer-block", pk=colleague.pk), {"blocked": "1"}, follow=True)
        colleague.refresh_from_db()
        assert not colleague.is_blocked
        assert "Staff accounts are blocked in the Django admin" in response.content.decode()

    def test_list_shows_orders_and_spending_on_delivered_orders_only(self, staff_client, customer, htmx):
        OrderFactory(user=customer, status=OrderStatus.DELIVERED, total=Decimal("500"))
        OrderFactory(user=customer, status=OrderStatus.CANCELLED, total=Decimal("900"))
        row = staff_client.get(url("customer-list"), **htmx).context["page"][0]
        assert (row.order_count, row.spent) == (2, Decimal("500"))


class TestReviews:
    def test_hide_with_a_reason_then_show(self, staff_client, customer, htmx):
        review = Review.objects.create(user=customer, product=ProductFactory(), rating=1, body="Spam link")

        response = staff_client.post(url("review-visibility", pk=review.pk), {"hidden": "1", "reason": "Spam"}, **htmx)
        review.refresh_from_db()
        assert (review.is_hidden, review.hidden_reason) == (True, "Spam")
        assert response.content.decode().lstrip().startswith(f'<tr id="review-{review.pk}"')

        staff_client.post(url("review-visibility", pk=review.pk), {"hidden": "0"}, **htmx)
        review.refresh_from_db()
        assert (review.is_hidden, review.hidden_reason) == (False, "")
