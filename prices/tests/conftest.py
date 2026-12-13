from pytest_factoryboy import register

from prices.tests.factories import PriceFactory
from products.tests.factories import ProductFactory

# Exposes `price_factory`/`price` and `product_factory`/`product` fixtures.
register(ProductFactory)
register(PriceFactory)
