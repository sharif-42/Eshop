from pytest_factoryboy import register

from catalogs.tests.factories import CatalogFactory, CatalogProductFactory
from prices.tests.factories import PriceFactory
from products.tests.factories import ProductFactory

# Exposes `<name>_factory` and `<name>` fixtures for each factory.
register(ProductFactory)
register(PriceFactory)
register(CatalogFactory)
register(CatalogProductFactory)
