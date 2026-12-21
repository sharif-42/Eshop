from django.conf import settings

from notifications.models.sms_message import SmsKind
from notifications.services.sms_service import SmsService
from orders.constants import OrderStatus


def order_number(order) -> str:
    """The short order number the storefront shows: the UUID's first block, upper-case."""
    return str(order.uuid).split("-")[0].upper()


def taka(amount) -> str:
    """৳ and the amount without trailing zeros: ৳589, ৳1000.5."""
    text = f"{amount:.2f}".rstrip("0").rstrip(".")
    return f"৳{text}"


class OrderNotificationService:
    """
    The customer's SMS for each order step, in Bangla. Sent to the account's phone number, or for a
    guest order (no account) to the order's phone number, with the order link from the start.
    """
    sms_service_class = SmsService

    KINDS = {
        OrderStatus.PENDING: SmsKind.ORDER_PLACED,
        OrderStatus.CONFIRMED: SmsKind.ORDER_CONFIRMED,
        OrderStatus.SHIPPED: SmsKind.ORDER_SHIPPED,
        OrderStatus.DELIVERED: SmsKind.ORDER_DELIVERED,
        OrderStatus.CANCELLED: SmsKind.ORDER_CANCELLED,
    }

    def status_changed(self, order):
        """Send the SMS for the order's current status. Call after the change is committed."""
        kind = self.KINDS.get(order.status)
        if kind is None:
            return None
        phone_number = order.phone_number if order.is_guest else order.user.phone_number
        return self.sms_service_class().send(phone_number, self.text_for(order), kind, order=order)

    def text_for(self, order) -> str:
        shop, number = settings.SHOP_NAME, order_number(order)
        if order.status == OrderStatus.PENDING:
            placed = f"{shop}: আপনার অর্ডার #{number} গ্রহণ করা হয়েছে। মোট {taka(order.total)}, ক্যাশ অন ডেলিভারি।"
            # A guest has no account to find the order in, so the link comes with the first SMS.
            return f"{placed}{self._order_link(order)}" if order.is_guest else placed
        if order.status == OrderStatus.CONFIRMED:
            return f"{shop}: অর্ডার #{number} নিশ্চিত হয়েছে। শীঘ্রই পাঠানো হবে।"
        if order.status == OrderStatus.SHIPPED:
            return f"{shop}: অর্ডার #{number} পাঠানো হয়েছে।{self._courier_details(order)}"
        if order.status == OrderStatus.DELIVERED:
            # Guests can't review, so they get the plain order link.
            link = self._order_link(order) if order.is_guest else self._review_link(order)
            return f"{shop}: অর্ডার #{number} ডেলিভারি হয়েছে। ধন্যবাদ!{link}"
        return f"{shop}: অর্ডার #{number} বাতিল করা হয়েছে।"

    @staticmethod
    def _courier_details(order) -> str:
        parts = []
        if order.courier_name:
            parts.append(f"কুরিয়ার: {order.courier_name}")
        if order.tracking_number:
            parts.append(f"ট্র্যাকিং: {order.tracking_number}")
        return f" {', '.join(parts)}।" if parts else ""

    @staticmethod
    def _order_url(order) -> str:
        """The storefront's order page (guest orders are served at the same path); empty without STOREFRONT_URL."""
        base = settings.STOREFRONT_URL.rstrip("/")
        return f"{base}/orders/{order.uuid}" if base else ""

    def _review_link(self, order) -> str:
        url = self._order_url(order)
        return f" রিভিউ দিন: {url}" if url else ""

    def _order_link(self, order) -> str:
        url = self._order_url(order)
        return f" অর্ডার দেখুন: {url}" if url else ""
