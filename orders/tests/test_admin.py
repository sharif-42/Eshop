from decimal import Decimal

import pytest
from django.test import Client

from locations.tests.factories import DistrictFactory
from orders.models import DeliveryOption

pytestmark = pytest.mark.django_db


def test_admin_adds_a_district_limited_option_and_records_who_changed_it(django_user_model):
    first = django_user_model.objects.create_superuser("01799999998", "Admin-Pass-42")
    second = django_user_model.objects.create_superuser("01799999997", "Admin-Pass-42")
    dhaka = DistrictFactory(name="Dhaka")
    form = {"name": "Instant delivery", "code": "instant", "charge": "300", "districts": [dhaka.pk], "sort_order": 1,
            "is_active": "on"}

    client = Client()
    client.force_login(first)
    assert client.post("/admin/orders/deliveryoption/add/", form).status_code == 302
    option = DeliveryOption.objects.get(code="instant")
    client.force_login(second)
    assert client.post(f"/admin/orders/deliveryoption/{option.pk}/change/", {**form, "charge": "250"}).status_code == 302

    option.refresh_from_db()
    assert (option.charge, list(option.districts.all()), option.created_by, option.updated_by) == (
        Decimal("250"), [dhaka], first, second,
    )
