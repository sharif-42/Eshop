import factory

from catalogs.models import Catalog, CatalogProduct
from products.tests.factories import ProductFactory


class CatalogFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = Catalog

    code = factory.Sequence(lambda n: f"catalog-{n}")
    name = factory.Sequence(lambda n: f"Catalog {n}")
    is_active = True
    sort_order = 0


class CatalogProductFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = CatalogProduct

    catalog = factory.SubFactory(CatalogFactory)
    product = factory.SubFactory(ProductFactory)
    sort_order = 0
