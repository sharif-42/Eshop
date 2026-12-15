import pytest
from pytest_factoryboy import register

from products.tests.factories import ProductFactory

register(ProductFactory)


@pytest.fixture
def user(django_user_model):
    return django_user_model.objects.create_user(phone_number="01711000021", password="test-pass")
