import factory

from catalogs.models import Catalog, CatalogImage, CatalogProduct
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


class CatalogImageFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = CatalogImage

    catalog = factory.SubFactory(CatalogFactory)
    image = factory.django.ImageField(filename="banner.png", width=2, height=2)
    alt_text = "Banner"
    sort_order = 0
