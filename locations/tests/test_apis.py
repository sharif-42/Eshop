import pytest
from django.urls import reverse
from rest_framework.test import APIClient

from locations.models import Area, District, Division

pytestmark = pytest.mark.django_db

DIVISIONS_URL = reverse("api/v1/:locations:division-list")


def districts_url(code):
    return reverse("api/v1/:locations:district-list", kwargs={"code": code})


def areas_url(code):
    return reverse("api/v1/:locations:area-list", kwargs={"code": code})


def test_seed_covers_bangladesh_and_dhaka_city():
    assert (Division.objects.count(), District.objects.count()) == (8, 64)
    gulshan = Area.objects.get(code="dhaka-gulshan")
    assert (gulshan.kind, gulshan.district.code, gulshan.district.division.code) == ("thana", "dhaka", "dhaka")


def test_walk_the_tree_from_division_to_area(division_factory, district_factory, area_factory):
    division = division_factory(code="north", name="North", bn_name="উত্তর")
    district = district_factory(division=division, code="hill", name="Hill", bn_name="পাহাড়")
    district_factory(division=division, code="gone", name="Gone", is_active=False)
    area_factory(district=district, code="hill-b", name="B", bn_name="খ")
    area_factory(district=district, code="hill-a", name="A", bn_name="ক", kind="thana")
    area_factory(district=district, code="hill-x", name="X", is_active=False)

    client = APIClient()
    assert {"code": "north", "name": "North", "bn_name": "উত্তর"} in client.get(DIVISIONS_URL).json()
    assert client.get(districts_url("north")).json() == [{"code": "hill", "name": "Hill", "bn_name": "পাহাড়"}]
    assert client.get(areas_url("hill")).json() == [
        {"code": "hill-a", "name": "A", "bn_name": "ক", "kind": "thana"},
        {"code": "hill-b", "name": "B", "bn_name": "খ", "kind": "upazila"},
    ]


def test_unknown_or_inactive_parent_is_not_found(district_factory):
    inactive = district_factory(is_active=False)
    client = APIClient()

    response = client.get(districts_url("nowhere"))
    assert (response.status_code, response.json()["error_code"]) == (404, "DIVISION_NOT_FOUND")
    response = client.get(areas_url(inactive.code))
    assert (response.status_code, response.json()["error_code"]) == (404, "DISTRICT_NOT_FOUND")
