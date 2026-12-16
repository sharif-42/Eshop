from decimal import Decimal

from django.db.models import F, OuterRef, Subquery
from django.db.models.functions import Coalesce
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

    def get_product_prices(self, products, at=None) -> dict[int, Decimal]:
        """
        Return ``{product_id: price}`` for ``products`` at ``at`` (default: now), in one query.

        Same rule as ``get_product_price``: the covering active Price, else ``default_price``.
        """
        at = at or timezone.now()
        products = list(products)
        covering = dict(
            self.model.objects
            .filter(product__in=products, is_active=True, valid_from__lte=at, valid_until__gt=at)
            .values_list("product_id", "amount")
        )
        return {product.id: covering.get(product.id, product.default_price) for product in products}

    def current_price_expression(self, at=None):
        """
        A query expression for a Product queryset's price at ``at`` (default: now), for annotating,
        filtering and sorting in the database. Same rule as ``get_product_price``.
        """
        at = at or timezone.now()
        covering = self.model.objects.filter(
            product=OuterRef("pk"), is_active=True, valid_from__lte=at, valid_until__gt=at,
        ).values("amount")[:1]
        return Coalesce(Subquery(covering), F("default_price"))

    # --- staff edits -------------------------------------------------------------------------

    def get_price_windows(self, product):
        """All of the product's price windows, latest start first."""
        return self.model.objects.filter(product=product).order_by("-valid_from", "-id")

    def add_price(self, product, amount, valid_from, valid_until, user) -> Price:
        """Add an active price window; PriceValidator refuses one overlapping another active window."""
        price = self.model(product=product, amount=amount, valid_from=valid_from, valid_until=valid_until,
                           code=f"{product.code[:110]}-{valid_from:%Y%m%d%H%M}", created_by=user, updated_by=user)
        price.save()
        return price

    def deactivate_price(self, price, user) -> Price:
        price.is_active = False
        price.updated_by = user
        price.save()
        return price
