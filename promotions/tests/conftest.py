from pytest_factoryboy import register

from catalogs.tests.factories import CatalogFactory
from products.tests.factories import ProductFactory
from promotions.tests.factories import PromotionFactory

# Exposes `<name>_factory` and `<name>` fixtures for each factory.
register(ProductFactory)
register(CatalogFactory)
register(PromotionFactory)
