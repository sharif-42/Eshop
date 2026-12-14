from decimal import Decimal

from orders.models import DeliverySettings


class DeliveryService:
    def get_charge(self) -> Decimal:
        """The flat delivery charge for a new order."""
        return DeliverySettings.load().charge
