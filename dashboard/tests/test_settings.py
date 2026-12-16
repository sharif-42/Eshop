import pytest
from django.urls import reverse

from locations.models import District
from orders.models import DeliveryOption

pytestmark = pytest.mark.django_db


def url(name, **kwargs):
    return reverse(f"dashboard:{name}", kwargs=kwargs)


@pytest.fixture
def superuser_client(client, make_user):
    admin = make_user("01700000000", is_staff=True, is_superuser=True)
    client.force_login(admin)
    client.admin = admin
    return client


class TestDeliveryOptions:
    def test_create_with_districts_then_the_code_stays_on_edit(self, staff_client):
        districts = list(District.objects.filter(is_active=True)[:2])
        data = {"name": "Inside Dhaka", "code": "inside-dhaka", "description": "", "charge": "60",
                "sort_order": 1, "is_active": "on", "districts": [d.pk for d in districts]}

        assert staff_client.post(url("delivery-new"), {**data, "code": "new"}).status_code == 200
        response = staff_client.post(url("delivery-new"), data)
        option = DeliveryOption.objects.get(code="inside-dhaka")
        assert response["Location"] == url("delivery-list")
        assert set(option.districts.all()) == set(districts)

        staff_client.post(url("delivery-detail", code=option.code),
                          {**data, "code": "changed", "charge": "80", "districts": []})
        option.refresh_from_db()
        assert (option.code, option.charge, option.districts.count()) == ("inside-dhaka", 80, 0)


class TestStaff:
    def test_only_superusers_see_the_staff_page(self, staff_client):
        assert staff_client.get(url("staff-list")).status_code == 403

    def test_add_staff_by_phone_in_any_format(self, superuser_client, make_user):
        member = make_user("01733333333")

        response = superuser_client.post(url("staff-list"), {"identifier": "01733-333333"})

        member.refresh_from_db()
        assert response["Location"] == url("staff-list")
        assert member.is_staff

    def test_unknown_account_is_refused(self, superuser_client):
        response = superuser_client.post(url("staff-list"), {"identifier": "01799999999"})

        assert "identifier" in response.context["form"].errors

    def test_remove_access_but_not_your_own_or_a_superusers(self, superuser_client, make_user):
        member = make_user("01733333333", is_staff=True)
        other_admin = make_user("01744444444", is_staff=True, is_superuser=True)

        for target in (member, other_admin, superuser_client.admin):
            superuser_client.post(url("staff-remove", pk=target.pk))

        for target in (member, other_admin, superuser_client.admin):
            target.refresh_from_db()
        assert (member.is_staff, other_admin.is_staff, superuser_client.admin.is_staff) == (False, True, True)
