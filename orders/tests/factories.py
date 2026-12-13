from decimal import Decimal

import factory

from orders.models import Order, OrderItem
from products.tests.factories import ProductFactory


class OrderFactory(factory.django.DjangoModelFactory):
    """Pending order; pass ``user``."""

    class Meta:
        model = Order

    total = Decimal("100.00")


class OrderItemFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = OrderItem

    order = factory.SubFactory(OrderFactory)
    product = factory.SubFactory(ProductFactory)
    product_code = factory.SelfAttribute("product.code")
    product_name = factory.SelfAttribute("product.name")
    unit_price = Decimal("100.00")
    quantity = 1
    line_total = Decimal("100.00")
