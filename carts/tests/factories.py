import factory

from carts.models import Cart, CartItem
from products.tests.factories import ProductFactory, default_variant


class CartFactory(factory.django.DjangoModelFactory):
    """Guest cart (no user)."""

    class Meta:
        model = Cart


class CartItemFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = CartItem

    cart = factory.SubFactory(CartFactory)
    product = factory.SubFactory(ProductFactory)
    variant = factory.LazyAttribute(lambda item: default_variant(item.product))
    quantity = 1
