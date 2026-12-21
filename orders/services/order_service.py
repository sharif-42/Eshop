from uuid import UUID

from django.db import transaction
from django.utils import timezone

from carts.models import Cart
from carts.services import CartService
from orders.constants import OrderStatus, PaymentMethod, PaymentStatus, can_change_status
from orders.exceptions import (
    AddressRequiredException,
    CartEmptyException,
    InvalidStatusChangeException,
    OrderNotCancellableException,
    OrderNotFoundException,
    ProductsNotAvailableException,
)
from orders.models import Order, OrderItem, OrderStatusChange
from orders.services.delivery_service import DeliveryService
from inventory.services import StockService
from notifications.services import OrderNotificationService
from users.models import Address
from users.services import ADDRESS_FIELDS, AddressService


def address_snapshot(address) -> dict:
    """The Order fields that copy a delivery address (a saved Address, or validated address data)."""
    if isinstance(address, Address):
        address = {field: getattr(address, field) for field in ADDRESS_FIELDS}
    area = address["area"]
    district = area.district
    division = district.division
    return {
        "recipient_name": address["recipient_name"],
        "phone_number": address["phone_number"],
        "address_line": address["address_line"],
        "postcode": address["postcode"],
        "area_name": area.name,
        "area_bn_name": area.bn_name,
        "district_name": district.name,
        "district_bn_name": district.bn_name,
        "division_name": division.name,
        "division_bn_name": division.bn_name,
    }


class OrderService:
    model = Order
    cart_service_class = CartService
    address_service_class = AddressService
    delivery_service_class = DeliveryService
    stock_service_class = StockService
    notification_service_class = OrderNotificationService

    @transaction.atomic
    def create_order(
        self, user, cart, note="", address=None, save_as_default=False,
        delivery_option=None, payment_method=PaymentMethod.CASH_ON_DELIVERY,
    ) -> Order:
        """
        Turn ``cart`` into a pending order at current prices plus the delivery charge, then empty the cart.

        Delivers to ``address`` (validated address data) when given, and with ``save_as_default``
        also saves it as the user's default; otherwise to the user's saved address. A guest order
        has ``user=None`` and so needs ``address``; ``cart`` is ``None`` when the guest has none. Uses the
        ``delivery_option`` code, or the default option for the address's district. Fails without
        changing anything if the cart is empty, holds unavailable products, there isn't enough stock,
        there is no address, or the option doesn't deliver there. Takes the stock of tracked products.
        """
        if cart is None:
            raise CartEmptyException()
        # Lock the cart so a double-submitted checkout can't order the same cart twice.
        Cart.objects.select_for_update().filter(pk=cart.pk).first()
        cart_service = self.cart_service_class()
        # Same prices and availability rule the customer saw in the cart.
        summary = cart_service.get_cart_summary(cart)
        lines = summary["items"]

        if not lines:
            raise CartEmptyException()
        unavailable = [line["variant"].code for line in lines if not line["available"]]
        if unavailable:
            raise ProductsNotAvailableException(errors=unavailable)

        stock_service = self.stock_service_class()
        # Locks the variants until the transaction ends, so the stock checked here is the stock taken below.
        stock_service.reserve(lines)

        address_service = self.address_service_class()
        new_address = address is not None
        if not new_address:
            address = address_service.find_address(user) if user is not None else None
            if address is None:
                raise AddressRequiredException()
        area = address["area"] if new_address else address.area
        option = self.delivery_service_class().get_option(area.district, delivery_option)
        if new_address and save_as_default and user is not None:
            address_service.save_address(user, address)

        subtotal = summary["total"]
        order = self.model.objects.create(
            user=user,
            note=note,
            subtotal=subtotal,
            delivery_option_code=option.code,
            delivery_option_name=option.name,
            delivery_charge=option.charge,
            total=subtotal + option.charge,
            payment_method=payment_method,
            **address_snapshot(address),
        )
        OrderItem.objects.bulk_create([
            OrderItem(
                order=order,
                product=line["product"],
                variant=line["variant"],
                product_code=line["product"].code,
                product_name=line["product"].name,
                variant_code=line["variant"].code,
                variant_name=line["variant"].name,
                unit_price=line["price"],
                unit_cost=line["product"].purchase_price,
                quantity=line["quantity"],
                line_total=line["line_total"],
            )
            for line in lines
        ])
        OrderStatusChange.objects.create(order=order, status=OrderStatus.PENDING, changed_by=user)
        stock_service.record_sales(order, lines)
        cart_service.clear(cart)
        self._notify_after_commit(order)
        return order

    def get_guest_order(self, uuid) -> Order:
        """
        A guest order (no account) with its items. Its random UUID is the access key, like a secret
        link; an account's order, or a malformed UUID, is not found.
        """
        return self._find_order(uuid, user__isnull=True)

    def get_user_orders(self, user):
        """The user's orders, newest first."""
        return self.model.objects.filter(user=user)

    def get_user_order(self, user, uuid) -> Order:
        """The user's order with its items; anyone else's, or a malformed UUID, is not found."""
        return self._find_order(uuid, user=user)

    def _find_order(self, uuid, **filters) -> Order:
        order = None
        try:
            order = self.model.objects.prefetch_related("items", "status_changes").filter(
                uuid=UUID(str(uuid)), **filters).first()
        except ValueError:
            pass
        if order is None:
            raise OrderNotFoundException(message=f"Order Not Found with uuid: '{uuid}'")
        return order

    @transaction.atomic
    def cancel_order(self, order, user=None) -> Order:
        """The customer's cancel: only while the order is pending. Returns its stock."""
        order = self._lock(order)
        if order.status != OrderStatus.PENDING:
            # The current status lets the client say why ("already shipped") without refetching.
            raise OrderNotCancellableException(errors={"status": order.status})
        return self._apply(order, OrderStatus.CANCELLED, user)

    @transaction.atomic
    def change_status(self, order, status, user, *, note="", courier_name="", tracking_number="") -> Order:
        """
        Staff moving ``order`` to ``status``. Only forward moves are allowed (see STATUS_TRANSITIONS);
        anything else raises InvalidStatusChangeException. Shipping stores the courier details;
        cancelling stores ``note`` as the reason and returns the stock.
        """
        order = self._lock(order)
        if not can_change_status(order.status, status):
            raise InvalidStatusChangeException(
                message=f"Can't move order {order.uuid} from {order.get_status_display()} to "
                        f"{OrderStatus(status).label}.",
            )
        if status == OrderStatus.SHIPPED:
            order.courier_name = courier_name or order.courier_name
            order.tracking_number = tracking_number or order.tracking_number
        return self._apply(order, status, user, note=note)

    def _lock(self, order):
        # Locked until the transaction ends, so two changes to one order can't interleave.
        return self.model.objects.select_for_update().get(pk=order.pk)

    def _apply(self, order, status, user, note=""):
        order.status = status
        if status == OrderStatus.CANCELLED:
            order.cancellation_reason = note
        if status == OrderStatus.DELIVERED and order.payment_method == PaymentMethod.CASH_ON_DELIVERY:
            # The courier collected the cash on delivery.
            order.payment_status = PaymentStatus.PAID
            order.paid_at = timezone.now()
        order.save(update_fields=[
            "status", "courier_name", "tracking_number", "cancellation_reason", "payment_status", "paid_at",
            "updated_at",
        ])
        OrderStatusChange.objects.create(order=order, status=status, note=note, changed_by=user)
        if status == OrderStatus.CANCELLED:
            self.stock_service_class().return_for_order(order)
        self._notify_after_commit(order)
        return order

    def _notify_after_commit(self, order):
        """Text the customer once the change is saved; a rolled-back change sends nothing."""
        notifications = self.notification_service_class()
        transaction.on_commit(lambda: notifications.status_changed(order))
