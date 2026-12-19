from django.core.exceptions import ValidationError
from django.utils.translation import gettext_lazy as _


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

        if price.is_active and price.product_id and self._overlapping_prices().exists():
            raise ValidationError(
                _("This product already has an active price that overlaps "
                  "%(valid_from)s – %(valid_until)s."),
                params={"valid_from": price.valid_from, "valid_until": price.valid_until},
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
