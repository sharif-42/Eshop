from uuid import UUID

from django.db import transaction

from carts.models import Cart
from carts.services import CartService
from orders.constants import OrderStatus
from orders.exceptions import (
    CartEmptyException,
    OrderNotCancellableException,
    OrderNotFoundException,
    ProductsNotAvailableException,
)
from orders.models import Order, OrderItem


class OrderService:
    model = Order
    cart_service_class = CartService

    @transaction.atomic
    def create_order(self, user, cart, note="") -> Order:
        """
        Turn ``cart`` into a pending order at current prices, then empty the cart.

        Fails without changing anything if the cart is empty or holds unavailable products.
        """
        # Lock the cart so a double-submitted checkout can't order the same cart twice.
        Cart.objects.select_for_update().filter(pk=cart.pk).first()
        cart_service = self.cart_service_class()
        # Same prices and availability rule the customer saw in the cart.
        summary = cart_service.get_cart_summary(cart)
        lines = summary["items"]

        if not lines:
            raise CartEmptyException()
        unavailable = [line["product"].code for line in lines if not line["available"]]
        if unavailable:
            raise ProductsNotAvailableException(errors=unavailable)

        order = self.model.objects.create(user=user, note=note, total=summary["total"])
        OrderItem.objects.bulk_create([
            OrderItem(
                order=order,
                product=line["product"],
                product_code=line["product"].code,
                product_name=line["product"].name,
                unit_price=line["price"],
                quantity=line["quantity"],
                line_total=line["line_total"],
            )
            for line in lines
        ])
        cart_service.clear(cart)
        return order

    def get_user_orders(self, user):
        """The user's orders, newest first."""
        return self.model.objects.filter(user=user)

    def get_user_order(self, user, uuid) -> Order:
        """The user's order with its items; anyone else's, or a malformed UUID, is not found."""
        order = None
        try:
            order = self.model.objects.prefetch_related("items").filter(user=user, uuid=UUID(str(uuid))).first()
        except ValueError:
            pass
        if order is None:
            raise OrderNotFoundException(message=f"Order Not Found with uuid: '{uuid}'")
        return order

    @transaction.atomic
    def cancel_order(self, order) -> Order:
        """Cancel a pending order; any other status can't be cancelled by the customer."""
        # Lock so a concurrent staff status change can't be overwritten.
        order = self.model.objects.select_for_update().get(pk=order.pk)
        if order.status != OrderStatus.PENDING:
            raise OrderNotCancellableException()
        order.status = OrderStatus.CANCELLED
        order.save(update_fields=["status", "updated_at"])
        return order
