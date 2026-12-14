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
    return django_user_model.objects.create_user(phone_number="01711000002", password="test-pass")


@pytest.fixture
def other_user(django_user_model):
    return django_user_model.objects.create_user(phone_number="01711000003", password="test-pass")


@pytest.fixture
def area(db):
    from locations.tests.factories import AreaFactory
    return AreaFactory(code="test-area", name="Test Area", bn_name="পরীক্ষা")


@pytest.fixture
def saved_address(user, area):
    from users.models import Address
    return Address.objects.create(
        user=user, recipient_name="Saved Name", phone_number="+8801811000000",
        area=area, address_line="Saved line", postcode="1000",
    )
