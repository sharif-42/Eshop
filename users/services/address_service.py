from users.exceptions import AddressNotFoundException
from users.models import Address

# Fields an address is written with; `area` is an Area instance.
ADDRESS_FIELDS = ("recipient_name", "phone_number", "area", "address_line", "postcode")


class AddressService:
    model = Address

    def find_address(self, user) -> Address | None:
        return self.model.objects.select_related("area__district__division").filter(user=user).first()

    def get_address(self, user) -> Address:
        """The user's saved address; raises AddressNotFoundException when there is none."""
        address = self.find_address(user)
        if address is None:
            raise AddressNotFoundException()
        return address

    def save_address(self, user, data) -> Address:
        """Create the user's saved address, or replace it, with the validated ``data``."""
        address, _ = self.model.objects.update_or_create(
            user=user, defaults={field: data[field] for field in ADDRESS_FIELDS},
        )
        return address

    def delete_address(self, user):
        """Remove the user's saved address; raises AddressNotFoundException when there is none."""
        deleted, _ = self.model.objects.filter(user=user).delete()
        if not deleted:
            raise AddressNotFoundException()
