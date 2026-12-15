import pytest
from pytest_factoryboy import register

from orders.constants import OrderStatus
from orders.tests.factories import OrderFactory, OrderItemFactory
from products.tests.factories import ProductFactory

register(ProductFactory)
register(OrderFactory)
register(OrderItemFactory)


@pytest.fixture
def user(django_user_model):
    return django_user_model.objects.create_user(
        phone_number="01711000031", password="test-pass", first_name="Rahim", last_name="karim",
        email="rahim@example.com",
    )


@pytest.fixture
def buy(order_item_factory):
    """Give ``user`` an order of ``product`` in ``status`` (delivered by default)."""
    def _buy(user, product, status=OrderStatus.DELIVERED):
        return order_item_factory.create(order__user=user, order__status=status, product=product)
    return _buy
