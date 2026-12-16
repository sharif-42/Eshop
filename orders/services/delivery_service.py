from django.db import transaction
from django.db.models import Q

from locations.exceptions import AreaNotFoundException
from locations.services import LocationService
from orders.exceptions import DeliveryOptionNotAvailableException
from orders.models import DeliveryOption


class DeliveryService:
    """Active delivery options, which of them serve a district, and staff edits to them."""

    @transaction.atomic
    def create_option(self, data, user) -> DeliveryOption:
        """Create an option from form ``data`` (model fields; ``districts`` empty = every district)."""
        data = dict(data)
        districts = data.pop("districts", [])
        option = DeliveryOption(**data, created_by=user, updated_by=user)
        option.save()
        option.districts.set(districts)
        return option

    @staticmethod
    @transaction.atomic
    def update_option(option, data, user) -> DeliveryOption:
        """Change the fields in ``data``. The code is kept: orders copy it. Orders already placed keep their charge."""
        data = dict(data)
        data.pop("code", None)
        districts = data.pop("districts", None)
        for field, value in data.items():
            setattr(option, field, value)
        option.updated_by = user
        option.save()
        if districts is not None:
            option.districts.set(districts)
        return option

    def get_options(self, district=None):
        """
        Active options that deliver to ``district``, in order (the first is the default). Without a
        district, only the options that serve every district.
        """
        serves = Q(districts__isnull=True)
        if district is not None:
            serves |= Q(districts=district)
        return DeliveryOption.objects.filter(serves, is_active=True).distinct()

    def get_options_for_area(self, area_code=None):
        """Options for an address in this area (see get_options); raises AreaNotFoundException for an unknown area."""
        if not area_code:
            return self.get_options()
        area = LocationService().get_selectable_area(area_code)
        if area is None:
            raise AreaNotFoundException(message=f"Area Not Found with code: '{area_code}'")
        return self.get_options(area.district)

    def get_option(self, district, code=None) -> DeliveryOption:
        """
        The option with ``code`` if it delivers to ``district``, or the default one without a code.
        Raises DeliveryOptionNotAvailableException when there is no such option; its ``errors`` list
        the options that do serve the district (as GET /orders/delivery-options/ shows them), so the
        client can offer them without another request. An empty list means nothing delivers there.
        """
        options = list(self.get_options(district))
        option = next((o for o in options if o.code == code), None) if code else next(iter(options), None)
        if option is None:
            raise DeliveryOptionNotAvailableException(
                message=f"Delivery option '{code}' isn't available for this address." if code
                else "No delivery option is available for this address.",
                errors=self._describe(options),
            )
        return option

    @staticmethod
    def _describe(options):
        """Options in the shape of the delivery-options list (charge as a 5-place string, the first is default)."""
        return [
            {
                "code": option.code,
                "name": option.name,
                "description": option.description,
                "charge": f"{option.charge:.5f}",
                "is_default": index == 0,
            }
            for index, option in enumerate(options)
        ]

    def get_estimated_charge(self):
        """The charge of the default option that serves every district, or None when there isn't one."""
        option = self.get_options().first()
        return option.charge if option else None
