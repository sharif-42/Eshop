import factory

from carts.models import Cart, CartItem
from products.tests.factories import ProductFactory


class CartFactory(factory.django.DjangoModelFactory):
    """Guest cart (no user)."""

    class Meta:
        model = Cart


class CartItemFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = CartItem

    cart = factory.SubFactory(CartFactory)
    product = factory.SubFactory(ProductFactory)
    quantity = 1
