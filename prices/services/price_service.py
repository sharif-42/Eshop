from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Case, F, OuterRef, Subquery, When
from django.db.models.functions import Coalesce
from django.utils import timezone

from common.dates import shop_today

from prices.models import Price


@dataclass(frozen=True)
class PriceChange:
    """
    What a new price does to an active price it shares days with: ``shorten`` it to end on ``ends``, or
    turn it ``off`` (the new price starts on or before its first day). ``rest`` is the (first, last) days
    it keeps after the new price ends, added back as a price of its own; None when the new price covers
    the end too.
    """
    price: Price
    action: str
    ends: date | None = None
    rest: tuple[date, date] | None = None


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

    @staticmethod
    def regular_price(price, default_price) -> Decimal | None:
        """
        The usual price to show struck through next to ``price`` (today's): ``default_price`` when a
        set price below it is running, else None (no set price, or one at or above the usual price).
        """
        return default_price if price < default_price else None

    @staticmethod
    def regular_price_expression(current_price="current_price"):
        """
        ``regular_price`` as a query expression, for a Product queryset already annotated with
        ``current_price`` (``current_price_expression``): ``default_price`` when lower, else NULL.
        """
        return Case(When(**{f"{current_price}__lt": F("default_price")}, then=F("default_price")), default=None)

    # --- staff edits -------------------------------------------------------------------------

    def get_price_windows(self, product):
        """All of the product's price windows, latest start first."""
        return (self.model.objects.filter(product=product).select_related("replaced_by", "updated_by", "cut_by", "continues")
                .order_by("-valid_from", "-id"))

    def next_free_day(self, product, on=None):
        """The first day from ``on`` (default today) after every active price still running or to come."""
        on = on or shop_today()
        last = (self.model.objects.filter(product=product, is_active=True, valid_until__gte=on)
                .order_by("-valid_until").values_list("valid_until", flat=True).first())
        return max(on, last + timedelta(days=1)) if last else on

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

    def plan_price(self, product, valid_from, valid_until, today=None) -> list[PriceChange]:
        """
        What adding a price for valid_from..valid_until does to the product's active prices: an earlier
        one is shortened to end the day before, one starting inside the new days is turned off, and the
        days of either left after the new price ends come back as a price of their own (a split).
        Raises ValidationError when that would change a day before ``today``.
        """
        today = today or shop_today()
        overlapping = list(self.model.objects.filter(product=product, is_active=True, valid_from__lte=valid_until,
                                                     valid_until__gte=valid_from).order_by("valid_from"))
        if overlapping and valid_from < today:
            raise ValidationError("A new price that shares days with another one must start today or later; "
                                  "days already gone can't be changed.")
        changes = []
        for price in overlapping:
            rest = (valid_until + timedelta(days=1), price.valid_until) if price.valid_until > valid_until else None
            if price.valid_from < valid_from:
                changes.append(PriceChange(price, "shorten", ends=valid_from - timedelta(days=1), rest=rest))
            else:
                changes.append(PriceChange(price, "off", rest=rest))
        return changes

    @transaction.atomic
    def add_price_over(self, product, amount, valid_from, valid_until, user, today=None):
        """
        Add a price, making room for it (``plan_price``): earlier prices are cut short in place, keeping
        the last day first set in ``planned_until`` and the new price in ``cut_by``; ones it covers from
        their start are turned off (``replaced_by``); days left after it come back with ``continues``.
        Returns (new price, changes). All or nothing.
        """
        list(self.model.objects.select_for_update().filter(product=product, is_active=True))  # one at a time
        changes = self.plan_price(product, valid_from, valid_until, today)
        now = timezone.now()
        for change in changes:
            price = change.price
            if change.action == "shorten":
                price.planned_until = price.planned_until or price.valid_until
                price.valid_until, price.cut_at, price.updated_by = change.ends, now, user
                price.save()
            else:
                self.deactivate_price(price, user)
        new = self.add_price(product, amount, valid_from, valid_until, user)
        for change in changes:
            price = change.price
            if change.action == "shorten":
                price.cut_by = new
            else:
                price.replaced_by = new
            price.save()
            if change.rest:
                rest = self.add_price(product, price.amount, *change.rest, user)
                rest.continues = price
                rest.save()
        return new, changes

    @transaction.atomic
    def replace_price(self, price, amount, valid_from, valid_until, user) -> Price:
        """
        "Edit": turn ``price`` off and add a new one in its place, so the old price stays on record.
        Other prices sharing the new days make room as in ``add_price_over``. All or nothing.
        """
        self.deactivate_price(price, user)
        new, _ = self.add_price_over(price.product, amount, valid_from, valid_until, user)
        price.replaced_by = new
        price.save()
        return new

    def change_price_from(self, price, day, amount, valid_until, user):
        """
        A new price from ``day`` (after the price's first day, up to its last): the price is cut short to
        end the day before, in place, and the new amount runs from ``day`` to ``valid_until``.
        Returns (new price, changes).
        """
        if not price.valid_from < day <= price.valid_until:
            raise ValidationError(f"The day must be after {price.valid_from.day} {price.valid_from:%b %Y} and no "
                                  f"later than {price.valid_until.day} {price.valid_until:%b %Y}.")
        return self.add_price_over(price.product, amount, day, valid_until, user)

    def deactivate_price(self, price, user) -> Price:
        price.is_active = False
        price.updated_by = user
        price.save()
        return price
