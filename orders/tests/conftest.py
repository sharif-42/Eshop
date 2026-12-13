import pytest
from pytest_factoryboy import register

from carts.tests.factories import CartFactory, CartItemFactory
from orders.tests.factories import OrderFactory, OrderItemFactory
from prices.tests.factories import PriceFactory
from products.tests.factories import ProductFactory

# Exposes `<name>_factory` and `<name>` fixtures for each factory.
register(ProductFactory)
register(PriceFactory)
register(CartFactory)
register(CartItemFactory)
register(OrderFactory)
register(OrderItemFactory)


@pytest.fixture
def user(django_user_model):
    return django_user_model.objects.create_user(email="buyer@example.com", password="test-pass")


@pytest.fixture
def other_user(django_user_model):
    return django_user_model.objects.create_user(email="other@example.com", password="test-pass")
