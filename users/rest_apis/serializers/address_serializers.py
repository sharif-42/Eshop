from rest_framework import serializers

from locations.services import LocationService
from users.models import Address
from users.models.address import validate_postcode
from users.rest_apis.serializers.user_serializers import PhoneNumberField


class AreaCodeField(serializers.Field):
    """Takes an area code; returns the Area, which must be active (and its district and division)."""
    default_error_messages = {"invalid": "Select a valid area."}

    def to_internal_value(self, data):
        if not isinstance(data, str) or not data.strip():
            self.fail("invalid")
        area = LocationService().get_selectable_area(data.strip())
        if area is None:
            self.fail("invalid")
        return area

    def to_representation(self, value):
        return value.code


class AddressWriteSerializer(serializers.Serializer):
    """A delivery address as the client sends it: the saved address, or a new one at checkout."""
    recipient_name = serializers.CharField(max_length=255)
    phone_number = PhoneNumberField(max_length=32)
    area = AreaCodeField(help_text="Area code from /locations/districts/{code}/areas/.")
    address_line = serializers.CharField(max_length=512)
    postcode = serializers.CharField(
        required=False, allow_blank=True, max_length=4, default="", validators=[validate_postcode],
    )


def _location(location):
    return {"code": location.code, "name": location.name, "bn_name": location.bn_name}


class AddressSerializer(serializers.ModelSerializer):
    """The saved address, with its area, district and division spelled out."""
    area = serializers.SerializerMethodField()
    district = serializers.SerializerMethodField()
    division = serializers.SerializerMethodField()

    class Meta:
        model = Address
        fields = ["recipient_name", "phone_number", "address_line", "postcode", "area", "district", "division"]

    def get_area(self, obj):
        return {**_location(obj.area), "kind": obj.area.kind}

    def get_district(self, obj):
        return _location(obj.area.district)

    def get_division(self, obj):
        return _location(obj.area.district.division)
