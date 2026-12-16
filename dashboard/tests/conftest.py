import pytest
from django.test import Client

PASSWORD = "Staff-Pass-for-tests-7"


@pytest.fixture
def password():
    return PASSWORD


@pytest.fixture
def make_user(django_user_model):
    def _make(phone_number="01711111111", **extra):
        return django_user_model.objects.create_user(phone_number, PASSWORD, **extra)
    return _make


@pytest.fixture
def staff(make_user):
    return make_user(is_staff=True, first_name="Rina", last_name="Akter")


@pytest.fixture
def staff_client(staff):
    client = Client()
    client.force_login(staff)
    return client


@pytest.fixture
def htmx():
    """Headers htmx sends with a request that swaps part of the page."""
    return {"HTTP_HX_REQUEST": "true"}
