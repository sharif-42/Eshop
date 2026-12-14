from django.db.models import Q

from locations.exceptions import AreaNotFoundException
from locations.services import LocationService
from orders.exceptions import DeliveryOptionNotAvailableException
from orders.models import DeliveryOption


class DeliveryService:
    """Active delivery options, and which of them serve a district."""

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
        Raises DeliveryOptionNotAvailableException when there is no such option.
        """
        options = self.get_options(district)
        option = options.filter(code=code).first() if code else options.first()
        if option is None:
            raise DeliveryOptionNotAvailableException(
                message=f"Delivery option '{code}' isn't available for this address." if code
                else "No delivery option is available for this address.",
            )
        return option

    def get_estimated_charge(self):
        """The charge of the default option that serves every district, or None when there isn't one."""
        option = self.get_options().first()
        return option.charge if option else None
