import pytest
from pytest_factoryboy import register

from carts.tests.factories import CartFactory, CartItemFactory
from products.tests.factories import ProductFactory

register(ProductFactory)
register(CartFactory)
register(CartItemFactory)


@pytest.fixture
def user(django_user_model):
    return django_user_model.objects.create_user(phone_number="01711000009", password="test-pass")


@pytest.fixture
def saved_address(user):
    from locations.tests.factories import AreaFactory
    from users.models import Address
    return Address.objects.create(
        user=user, recipient_name="Name", phone_number="+8801811000000",
        area=AreaFactory(code="stock-area"), address_line="Line",
    )


@pytest.fixture
def tracked(product_factory):
    """A tracked product with the given stock (and optional extra fields)."""
    def _tracked(stock, **kwargs):
        return product_factory(track_stock=True, stock=stock, **kwargs)
    return _tracked
