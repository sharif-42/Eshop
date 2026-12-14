from datetime import timedelta
from decimal import Decimal

import factory
from django.utils import timezone

from products.models import Product, ProductImage


class ProductFactory(factory.django.DjangoModelFactory):
    """Active product whose validity window contains the current time. Untracked stock unless a test opts in."""

    class Meta:
        model = Product

    name = factory.Faker("sentence", nb_words=3)
    code = factory.Sequence(lambda n: f"product-{n}")
    is_active = True
    short_description = factory.Faker("sentence")
    long_description = factory.Faker("paragraph")
    valid_from = factory.LazyFunction(lambda: timezone.now() - timedelta(days=1))
    valid_until = factory.LazyFunction(lambda: timezone.now() + timedelta(days=1))
    default_price = Decimal("100.00")
    pre_order = False
    track_stock = False
    stock = 0


class ProductImageFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = ProductImage

    product = factory.SubFactory(ProductFactory)
    image = factory.django.ImageField(filename="photo.png", width=2, height=2)
    alt_text = "Photo"
    sort_order = 0
