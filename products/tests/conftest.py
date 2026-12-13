from pytest_factoryboy import register

from products.tests.factories import ProductFactory

# Exposes `product_factory` (the factory class) and `product` (a built instance) fixtures.
register(ProductFactory)
