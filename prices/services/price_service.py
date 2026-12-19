from datetime import timedelta
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import F, OuterRef, Subquery
from django.db.models.functions import Coalesce

from common.dates import shop_today

from prices.models import Price


class PriceService:
    model = Price

    def get_product_price(self, product, on=None) -> Decimal:
        """
        Return the price of ``product`` on the day ``on`` (default: the shop's today).

        The active Price whose days (valid_from to valid_until, both included) contain ``on`` wins;
        otherwise the product's ``default_price`` is used.
        """
        on = on or shop_today()
        amount = (
            self.model.objects
            .filter(product=product, is_active=True, valid_from__lte=on, valid_until__gte=on)
            .values_list("amount", flat=True)
            .first()
        )
        if amount is None:
            return product.default_price
        return amount

    def get_product_prices(self, products, on=None) -> dict[int, Decimal]:
        """
        Return ``{product_id: price}`` for ``products`` on the day ``on`` (default: today), in one query.

        Same rule as ``get_product_price``: the covering active Price, else ``default_price``.
        """
        on = on or shop_today()
        products = list(products)
        covering = dict(
            self.model.objects
            .filter(product__in=products, is_active=True, valid_from__lte=on, valid_until__gte=on)
            .values_list("product_id", "amount")
        )
        return {product.id: covering.get(product.id, product.default_price) for product in products}

    def current_price_expression(self, on=None):
        """
        A query expression for a Product queryset's price on the day ``on`` (default: today), for
        annotating, filtering and sorting in the database. Same rule as ``get_product_price``.
        """
        on = on or shop_today()
        covering = self.model.objects.filter(
            product=OuterRef("pk"), is_active=True, valid_from__lte=on, valid_until__gte=on,
        ).values("amount")[:1]
        return Coalesce(Subquery(covering), F("default_price"))

    # --- staff edits -------------------------------------------------------------------------

    def get_price_windows(self, product):
        """All of the product's price windows, latest start first."""
        return self.model.objects.filter(product=product).order_by("-valid_from", "-id")

    def add_price(self, product, amount, valid_from, valid_until, user) -> Price:
        """Add an active price window; PriceValidator refuses one overlapping another active window."""
        code = f"{product.code[:110]}-{valid_from:%Y%m%d}"
        taken = self.model.objects.filter(code__startswith=code).count()
        if taken:
            code = f"{code}-{taken + 1}"  # a window starting the same day as one turned off
        price = self.model(product=product, amount=amount, valid_from=valid_from, valid_until=valid_until,
                           code=code, created_by=user, updated_by=user)
        price.save()
        return price

    @transaction.atomic
    def replace_price(self, price, amount, valid_from, valid_until, user) -> Price:
        """
        Prices are never changed: turn ``price`` off and add a new one in its place, so the old price
        stays on record. Both happen or neither (a new price overlapping another active one is refused).
        """
        self.deactivate_price(price, user)
        return self.add_price(price.product, amount, valid_from, valid_until, user)

    @transaction.atomic
    def change_price_from(self, price, day, amount, valid_until, user) -> tuple[Price, Price]:
        """
        A new price from ``day``: ``price`` is turned off and replaced by the same amount ending the day
        before, and the new amount runs from ``day`` to ``valid_until``. Nothing is changed in place.
        Returns (earlier part, new price); all or nothing.
        """
        if not price.valid_from < day <= price.valid_until:
            raise ValidationError(f"The day must be after {price.valid_from:%-d %b %Y} and no later than "
                                  f"{price.valid_until:%-d %b %Y}.")
        self.deactivate_price(price, user)
        earlier = self.add_price(price.product, price.amount, price.valid_from, day - timedelta(days=1), user)
        later = self.add_price(price.product, amount, day, valid_until, user)
        return earlier, later

    def deactivate_price(self, price, user) -> Price:
        price.is_active = False
        price.updated_by = user
        price.save()
        return price
