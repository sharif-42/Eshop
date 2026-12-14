from pytest_factoryboy import register

from prices.tests.factories import PriceFactory
from products.tests.factories import ProductFactory, ProductImageFactory

# Exposes `product_factory` (the factory class) and `product` (a built instance) fixtures.
register(ProductFactory)
register(ProductImageFactory)
register(PriceFactory)
