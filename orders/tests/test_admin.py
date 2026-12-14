from decimal import Decimal

import pytest
from django.test import Client

from orders.models import DeliverySettings

pytestmark = pytest.mark.django_db


def test_admin_records_who_created_and_last_changed_the_delivery_charge(django_user_model):
    first = django_user_model.objects.create_superuser("01799999998", "Admin-Pass-42")
    second = django_user_model.objects.create_superuser("01799999997", "Admin-Pass-42")
    settings = DeliverySettings.load()  # created on first read, by nobody
    url = f"/admin/orders/deliverysettings/{settings.pk}/change/"

    for admin, charge in ((first, "60"), (second, "80")):
        client = Client()
        client.force_login(admin)
        assert client.post(url, {"charge": charge}).status_code == 302

    settings.refresh_from_db()
    assert (settings.charge, settings.created_by, settings.updated_by) == (Decimal("80"), first, second)
