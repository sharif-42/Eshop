from decimal import Decimal

import pytest
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APIClient

from locations.tests.factories import AreaFactory
from orders.models import DeliveryOption, Order
from products.tests.factories import default_variant
from users.models import Address

pytestmark = pytest.mark.django_db

OPTIONS_URL = reverse("api/v1/:orders:delivery-option-list")
ORDERS_URL = reverse("api/v1/:orders:order-list")


def client_for(user):
    client = APIClient()
    client.force_authenticate(user)
    return client


@pytest.fixture
def dhaka_area(db):
    return AreaFactory(code="dhanmondi", district__name="Dhaka")


@pytest.fixture
def options(dhaka_area):
    """The migration's Standard (every district) at ৳60, Instant for Dhaka only, and an inactive Express."""
    standard = DeliveryOption.objects.get(code="standard")
    standard.charge = Decimal("60")
    standard.save()
    instant = DeliveryOption.objects.create(code="instant", name="Instant delivery", charge="300", sort_order=1)
    instant.districts.add(dhaka_area.district)
    DeliveryOption.objects.create(code="express", name="Express", charge="200", sort_order=2, is_active=False)
    return standard, instant


@pytest.mark.parametrize("area_code, expected", [
    ("dhanmondi", ["standard", "instant"]),
    ("test-area", ["standard"]),   # outside Dhaka
    (None, ["standard"]),          # no address yet: only options that serve every district
])
def test_options_for_an_area_hide_other_districts_and_inactive_ones(options, area, area_code, expected):
    response = APIClient().get(OPTIONS_URL, {"area": area_code} if area_code else {})

    assert response.status_code == status.HTTP_200_OK
    assert [o["code"] for o in response.data] == expected
    assert [o["is_default"] for o in response.data] == [True] + [False] * (len(expected) - 1)


def test_unknown_area_is_not_found(options):
    response = APIClient().get(OPTIONS_URL, {"area": "nowhere"})

    assert (response.status_code, response.data["error_code"]) == (status.HTTP_404_NOT_FOUND, "AREA_NOT_FOUND")


class TestCheckout:

    @pytest.fixture
    def filled_cart(self, user, cart_factory, cart_item_factory, product_factory):
        cart = cart_factory(user=user)
        self.product = product_factory(track_stock=True, stock=5, default_price="100.00")
        cart_item_factory(cart=cart, product=self.product, quantity=2)
        return cart

    @staticmethod
    def address(area):
        return {"recipient_name": "Rahim", "phone_number": "01911000000", "area": area.code, "address_line": "Road 1"}

    def test_instant_in_its_district_is_charged_and_recorded(self, user, options, filled_cart, dhaka_area):
        payload = {"address": self.address(dhaka_area), "delivery_option": "instant"}

        response = client_for(user).post(ORDERS_URL, payload, format="json")

        assert response.status_code == status.HTTP_201_CREATED
        data = response.data
        assert data["delivery_option"] == {"code": "instant", "name": "Instant delivery"}
        assert (data["delivery_charge"], data["total"]) == ("300.00000", "500.00000")
        assert (data["payment_method"], data["payment_status"], data["paid_at"]) == ("cash_on_delivery", "unpaid", None)

    def test_option_that_does_not_serve_the_address_fails_and_changes_nothing(self, user, options, filled_cart, area):
        payload = {"address": self.address(area), "save_as_default": True, "delivery_option": "instant"}

        response = client_for(user).post(ORDERS_URL, payload, format="json")

        assert (response.status_code, response.data["error_code"]) == (
            status.HTTP_400_BAD_REQUEST, "DELIVERY_OPTION_NOT_AVAILABLE",
        )
        # The error offers what the options list would, so the picker can reload without a request.
        assert response.data["errors"] == APIClient().get(OPTIONS_URL, {"area": area.code}).data
        assert [o["code"] for o in response.data["errors"]] == ["standard"]
        assert not Order.objects.exists()
        assert not Address.objects.filter(user=user).exists()
        assert (filled_cart.items.count(), default_variant(self.product).stock) == (1, 5)
