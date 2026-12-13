from decimal import Decimal

from django.utils import timezone

from prices.models import Price


class PriceService:
    model = Price

    def get_product_price(self, product, at=None) -> Decimal:
        """
        Return the price of ``product`` at ``at`` (default: now).

        The active Price whose window [valid_from, valid_until) contains ``at`` wins;
        otherwise the product's ``default_price`` is used.
        """
        at = at or timezone.now()
        amount = (
            self.model.objects
            .filter(product=product, is_active=True, valid_from__lte=at, valid_until__gt=at)
            .values_list("amount", flat=True)
            .first()
        )
        if amount is None:
            return product.default_price
        return amount
