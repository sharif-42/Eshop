from datetime import timedelta
from decimal import Decimal

import factory
from django.utils import timezone

from prices.models import Price
from products.tests.factories import ProductFactory


class PriceFactory(factory.django.DjangoModelFactory):
    """Active price whose window contains the current time."""

    class Meta:
        model = Price

    product = factory.SubFactory(ProductFactory)
    code = factory.Sequence(lambda n: f"price-{n}")
    amount = Decimal("80.00")
    is_active = True
    valid_from = factory.LazyFunction(lambda: timezone.now() - timedelta(days=1))
    valid_until = factory.LazyFunction(lambda: timezone.now() + timedelta(days=1))
