from datetime import timedelta
from decimal import Decimal

import pytest
from django.utils import timezone

from prices.services import PriceService

pytestmark = pytest.mark.django_db

NOW = timezone.now()
DAY = timedelta(days=1)


@pytest.fixture
def priced_product(product_factory):
    return product_factory.create(default_price=Decimal("100.00"))


class TestGetProductPrice:

    def test_returns_covering_active_price(self, priced_product, price_factory):
        price_factory.create(product=priced_product, amount=Decimal("80.00"))

        assert PriceService().get_product_price(priced_product) == Decimal("80.00")

    def test_falls_back_to_default_price_without_prices(self, priced_product):
        assert PriceService().get_product_price(priced_product) == Decimal("100.00")

    @pytest.mark.parametrize(
        "overrides",
        [
            pytest.param({"is_active": False}, id="inactive"),
            pytest.param({"valid_from": NOW - 3 * DAY, "valid_until": NOW - DAY}, id="expired"),
            pytest.param({"valid_from": NOW + DAY, "valid_until": NOW + 3 * DAY}, id="future"),
        ],
    )
    def test_ignores_prices_that_do_not_apply(self, priced_product, price_factory, overrides):
        price_factory.create(product=priced_product, amount=Decimal("80.00"), **overrides)

        assert PriceService().get_product_price(priced_product) == Decimal("100.00")

    def test_ignores_other_products_prices(self, priced_product, price_factory):
        price_factory.create(amount=Decimal("80.00"))

        assert PriceService().get_product_price(priced_product) == Decimal("100.00")

    def test_window_end_is_exclusive(self, priced_product, price_factory):
        boundary = NOW + DAY
        price_factory.create(product=priced_product, amount=Decimal("80.00"),
                             valid_from=NOW, valid_until=boundary)
        price_factory.create(product=priced_product, amount=Decimal("70.00"),
                             valid_from=boundary, valid_until=NOW + 2 * DAY)

        service = PriceService()
        assert service.get_product_price(priced_product, at=boundary - timedelta(microseconds=1)) == Decimal("80.00")
        assert service.get_product_price(priced_product, at=boundary) == Decimal("70.00")


class TestGetProductPrices:

    def test_returns_covering_price_or_default_for_each_product(self, product_factory, price_factory):
        priced = product_factory.create(default_price=Decimal("100.00"))
        unpriced = product_factory.create(default_price=Decimal("50.00"))
        price_factory.create(product=priced, amount=Decimal("80.00"))

        prices = PriceService().get_product_prices([priced, unpriced])

        assert prices == {priced.id: Decimal("80.00"), unpriced.id: Decimal("50.00")}
