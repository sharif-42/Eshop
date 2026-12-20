import factory

from catalogs.tests.factories import CatalogFactory
from common.dates import shop_today
from promotions.models import Promotion


class PromotionFactory(factory.django.DjangoModelFactory):
    """A live promotion (from today, no end) linking to a new active catalog."""

    class Meta:
        model = Promotion

    title = factory.Sequence(lambda n: f"Promotion {n}")
    text = ""
    button_label = "Shop now"
    catalog = factory.SubFactory(CatalogFactory)
    product = None
    starts_at = factory.LazyFunction(shop_today)
    ends_at = None
    sort_order = 0
    is_active = True
