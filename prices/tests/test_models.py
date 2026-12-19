from datetime import timedelta
from decimal import Decimal

import pytest
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction

from common.dates import shop_today
from prices.models import Price

pytestmark = pytest.mark.django_db

NOW = shop_today()
DAY = timedelta(days=1)


class TestPriceFieldValidation:

    def test_amount_must_be_greater_than_zero(self, price_factory):
        with pytest.raises(ValidationError) as exc:
            price_factory.create(amount=Decimal("0"))

        assert "amount" in exc.value.message_dict

    def test_valid_until_can_not_be_before_valid_from(self, price_factory):
        with pytest.raises(ValidationError) as exc:
            price_factory.create(valid_from=NOW, valid_until=NOW - DAY)

        assert "valid_until" in exc.value.message_dict

    def test_a_one_day_window_is_allowed(self, price_factory):
        price_factory.create(valid_from=NOW, valid_until=NOW)

        assert Price.objects.count() == 1


class TestPriceOverlapValidation:

    def test_overlapping_active_price_is_rejected(self, product, price_factory):
        price_factory.create(product=product, valid_from=NOW, valid_until=NOW + 2 * DAY)

        with pytest.raises(ValidationError):
            price_factory.create(product=product, valid_from=NOW + DAY, valid_until=NOW + 3 * DAY)

    def test_back_to_back_prices_are_allowed(self, product, price_factory):
        price_factory.create(product=product, valid_from=NOW, valid_until=NOW + DAY)
        price_factory.create(product=product, valid_from=NOW + 2 * DAY, valid_until=NOW + 3 * DAY)

        assert Price.objects.filter(product=product).count() == 2

    def test_windows_sharing_a_day_overlap(self, product, price_factory):
        price_factory.create(product=product, valid_from=NOW, valid_until=NOW + DAY)

        with pytest.raises(ValidationError):
            price_factory.create(product=product, valid_from=NOW + DAY, valid_until=NOW + 2 * DAY)

    def test_overlap_with_inactive_price_is_allowed(self, product, price_factory):
        price_factory.create(product=product, valid_from=NOW, valid_until=NOW + 2 * DAY, is_active=False)
        price_factory.create(product=product, valid_from=NOW, valid_until=NOW + 2 * DAY)

        assert Price.objects.filter(product=product).count() == 2

    def test_reactivating_overlapping_inactive_price_is_rejected(self, product, price_factory):
        inactive = price_factory.create(product=product, valid_from=NOW, valid_until=NOW + 2 * DAY, is_active=False)
        price_factory.create(product=product, valid_from=NOW + DAY, valid_until=NOW + 3 * DAY)

        inactive.is_active = True
        with pytest.raises(ValidationError):
            inactive.save()

    def test_same_window_on_different_products_is_allowed(self, product_factory, price_factory):
        price_factory.create(product=product_factory.create(), valid_from=NOW, valid_until=NOW + DAY)
        price_factory.create(product=product_factory.create(), valid_from=NOW, valid_until=NOW + DAY)

        assert Price.objects.count() == 2

    def test_updating_a_price_does_not_conflict_with_itself(self, price_factory):
        price = price_factory.create()

        price.amount = Decimal("90.00")
        price.save()

        price.refresh_from_db()
        assert price.amount == Decimal("90.00")


class TestPriceDatabaseConstraints:

    def test_db_rejects_overlap_that_bypasses_save(self, product, price_factory):
        existing = price_factory.create(product=product, valid_from=NOW, valid_until=NOW + 2 * DAY)
        overlapping = price_factory.build(product=product, valid_from=NOW + DAY, valid_until=NOW + 3 * DAY)

        with pytest.raises(IntegrityError), transaction.atomic():
            Price.objects.bulk_create([overlapping])

        assert list(Price.objects.filter(product=product)) == [existing]
