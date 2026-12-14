import pytest
from django.urls import reverse
from rest_framework.test import APIClient

from users.models import Address

pytestmark = pytest.mark.django_db

ADDRESS_URL = reverse("api/v1/:users:me-address")


def client_for(user):
    client = APIClient()
    client.force_authenticate(user)
    return client


def address_payload(area, **overrides):
    return {
        "recipient_name": "Rahim Uddin",
        "phone_number": "01812-345678",
        "area": area.code,
        "address_line": "House 12, Road 5",
        "postcode": "1212",
        **overrides,
    }


def test_put_creates_then_replaces_the_one_saved_address(user, area):
    client = client_for(user)
    assert client.get(ADDRESS_URL).json()["error_code"] == "ADDRESS_NOT_FOUND"

    response = client.put(ADDRESS_URL, address_payload(area), format="json")
    assert response.status_code == 200
    district, division = area.district, area.district.division
    assert response.json() == {
        "recipient_name": "Rahim Uddin",
        "phone_number": "+8801812345678",
        "address_line": "House 12, Road 5",
        "postcode": "1212",
        "area": {"code": area.code, "name": area.name, "bn_name": area.bn_name, "kind": "upazila"},
        "district": {"code": district.code, "name": district.name, "bn_name": district.bn_name},
        "division": {"code": division.code, "name": division.name, "bn_name": division.bn_name},
    }

    client.put(ADDRESS_URL, address_payload(area, recipient_name="Karim", postcode=""), format="json")
    assert Address.objects.filter(user=user).count() == 1
    assert client.get(ADDRESS_URL).json()["recipient_name"] == "Karim"


def test_delete_removes_the_saved_address(user, area):
    client = client_for(user)
    client.put(ADDRESS_URL, address_payload(area), format="json")

    assert client.delete(ADDRESS_URL).status_code == 204
    assert client.get(ADDRESS_URL).status_code == 404
    assert client.delete(ADDRESS_URL).status_code == 404


def test_invalid_address_is_refused(user, area):
    area.district.is_active = False
    area.district.save()

    response = client_for(user).put(
        ADDRESS_URL, address_payload(area, phone_number="12345", postcode="12"), format="json",
    )

    assert response.status_code == 400
    assert response.json()["error_code"] == "INVALID_INPUT"
    assert set(response.json()["errors"]) == {"area", "phone_number", "postcode"}
    assert not Address.objects.exists()


def test_anonymous_requests_are_rejected():
    assert APIClient().get(ADDRESS_URL).status_code == 401
