from datetime import timedelta
from decimal import Decimal

import pytest
from django.core.exceptions import ValidationError

from common.dates import shop_today
from prices.services import PriceService

pytestmark = pytest.mark.django_db

NOW = shop_today()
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

    def test_both_days_of_a_window_are_included(self, priced_product, price_factory):
        price_factory.create(product=priced_product, amount=Decimal("80.00"),
                             valid_from=NOW, valid_until=NOW + DAY)
        price_factory.create(product=priced_product, amount=Decimal("70.00"),
                             valid_from=NOW + 2 * DAY, valid_until=NOW + 3 * DAY)

        service = PriceService()
        assert service.get_product_price(priced_product, on=NOW + DAY) == Decimal("80.00")
        assert service.get_product_price(priced_product, on=NOW + 2 * DAY) == Decimal("70.00")
        assert service.get_product_price(priced_product, on=NOW + 4 * DAY) == Decimal("100.00")


class TestGetProductPrices:

    def test_returns_covering_price_or_default_for_each_product(self, product_factory, price_factory):
        priced = product_factory.create(default_price=Decimal("100.00"))
        unpriced = product_factory.create(default_price=Decimal("50.00"))
        price_factory.create(product=priced, amount=Decimal("80.00"))

        prices = PriceService().get_product_prices([priced, unpriced])

        assert prices == {priced.id: Decimal("80.00"), unpriced.id: Decimal("50.00")}


class TestAddPriceOver:

    def test_a_price_covering_another_from_its_start_turns_it_off_and_keeps_the_rest(
        self, priced_product, price_factory
    ):
        later = price_factory.create(product=priced_product, amount=Decimal("70.00"),
                                     valid_from=NOW + 20 * DAY, valid_until=NOW + 25 * DAY)

        new, _ = PriceService().add_price_over(priced_product, Decimal("80.00"), NOW + 5 * DAY, NOW + 21 * DAY, None)

        later.refresh_from_db()
        assert (later.is_active, later.replaced_by) == (False, new)
        rest = priced_product.prices.get(is_active=True, amount=Decimal("70.00"))
        assert (rest.valid_from, rest.valid_until, rest.continues) == (NOW + 22 * DAY, NOW + 25 * DAY, later)

    def test_a_refused_price_changes_nothing(self, priced_product, price_factory):
        running = price_factory.create(product=priced_product, valid_from=NOW - 5 * DAY, valid_until=NOW + 5 * DAY)

        with pytest.raises(ValidationError):
            PriceService().add_price_over(priced_product, Decimal("80.00"), NOW - DAY, NOW + 2 * DAY, None)

        running.refresh_from_db()
        assert running.valid_until == NOW + 5 * DAY and running.is_active
        assert priced_product.prices.count() == 1
