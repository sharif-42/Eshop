from datetime import timedelta
from decimal import Decimal

import factory

from common.dates import shop_today
from products.models import Brand, Product, ProductImage, ProductVariant


class BrandFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = Brand

    name = factory.Sequence(lambda n: f"Brand {n}")
    code = factory.Sequence(lambda n: f"brand-{n}")
    is_active = True


class ProductFactory(factory.django.DjangoModelFactory):
    """Active product whose validity window contains the current time. Untracked stock unless a test opts in."""

    class Meta:
        model = Product

    name = factory.Faker("sentence", nb_words=3)
    code = factory.Sequence(lambda n: f"product-{n}")
    is_active = True
    short_description = factory.Faker("sentence")
    long_description = factory.Faker("paragraph")
    valid_from = factory.LazyFunction(lambda: shop_today() - timedelta(days=1))
    valid_until = factory.LazyFunction(lambda: shop_today() + timedelta(days=1))
    default_price = Decimal("100.00")
    pre_order = False
    track_stock = False

    @factory.post_generation
    def stock(product, create, extracted, **kwargs):
        """``ProductFactory(track_stock=True, stock=5)`` sets the default variant's stock."""
        if create and extracted:
            ProductVariant.objects.filter(product=product, is_default=True).update(stock=extracted)


def default_variant(product):
    return ProductVariant.objects.get(product=product, is_default=True)


class ProductImageFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = ProductImage

    product = factory.SubFactory(ProductFactory)
    image = factory.django.ImageField(filename="photo.png", width=2, height=2)
    alt_text = "Photo"
    sort_order = 0
