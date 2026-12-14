from pytest_factoryboy import register

from products.tests.factories import ProductFactory, ProductImageFactory

# Exposes `product_factory` (the factory class) and `product` (a built instance) fixtures.
register(ProductFactory)
register(ProductImageFactory)
