from datetime import timedelta

import pytest
from django.utils import timezone
from pytest_factoryboy import register

from carts.models import Cart
from carts.services import CART_EXPIRY_DAYS
from carts.tests.factories import CartFactory, CartItemFactory
from prices.tests.factories import PriceFactory
from products.tests.factories import ProductFactory, ProductImageFactory

# Exposes `<name>_factory` and `<name>` fixtures for each factory.
register(ProductFactory)
register(ProductImageFactory)
register(PriceFactory)
register(CartFactory)
register(CartItemFactory)


@pytest.fixture
def user(django_user_model):
    return django_user_model.objects.create_user(phone_number="01711000001", password="test-pass")


@pytest.fixture
def expire():
    """Push a cart's last change past the expiry window (bypasses auto_now)."""
    def _expire(cart):
        old = timezone.now() - timedelta(days=CART_EXPIRY_DAYS, minutes=1)
        Cart.objects.filter(pk=cart.pk).update(updated_at=old)
    return _expire
