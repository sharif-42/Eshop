from decimal import Decimal

from django.core.exceptions import ValidationError
from django.utils.translation import gettext_lazy as _


def day_label(day) -> str:
    """A date as "1 Jan 2027"."""
    return f"{day.day} {day:%b %Y}"


class PriceValidator:
    """
    Model-level rules for a Price, run on every save via ``Price.validators``.

    The window runs from valid_from to valid_until, both days included.
    """

    def __init__(self, obj):
        self.obj = obj

    def validate(self):
        price = self.obj
        if price.valid_from is None or price.valid_until is None:
            # Missing dates are already reported by field validation.
            return

        if price.valid_until < price.valid_from:
            raise ValidationError(
                {"valid_until": _("valid_until can't be before valid_from.")}
            )

        clash = self._overlapping_prices().order_by("valid_from").first() if price.is_active and price.product_id else None
        if clash:
            raise ValidationError(
                _("These days overlap the active price of %(amount)s from %(valid_from)s to %(valid_until)s."),
                params={"amount": f"৳{clash.amount.quantize(Decimal('0.01')):,}", "valid_from": day_label(clash.valid_from),
                        "valid_until": day_label(clash.valid_until)},
                code="overlap",
            )

    def _overlapping_prices(self):
        price = self.obj
        return (
            type(price).objects
            .filter(
                product_id=price.product_id,
                is_active=True,
                valid_from__lte=price.valid_until,
                valid_until__gte=price.valid_from,
            )
            .exclude(pk=price.pk)
        )
