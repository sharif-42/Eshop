from datetime import timedelta

import pytest

from common.dates import shop_today
from promotions.services import PromotionService

pytestmark = pytest.mark.django_db

DAY = timedelta(days=1)


def current(day=None):
    return PromotionService().current(day)


class TestCurrentPromotion:
    def test_none_without_promotions(self):
        assert current() is None

    def test_first_and_last_days_are_included(self, promotion_factory):
        today = shop_today()
        promotion = promotion_factory(starts_at=today, ends_at=today + DAY)

        assert current(today - DAY) is None
        assert current(today) == promotion
        assert current(today + DAY) == promotion
        assert current(today + 2 * DAY) is None

    def test_open_ended_runs_on(self, promotion_factory):
        promotion = promotion_factory(starts_at=shop_today() - 30 * DAY, ends_at=None)
        assert current(shop_today() + 365 * DAY) == promotion

    def test_default_day_is_the_shops_today(self, promotion_factory):
        promotion_factory(starts_at=shop_today() + DAY)
        assert current() is None

    def test_switched_off_is_left_out(self, promotion_factory):
        promotion_factory(is_active=False)
        assert current() is None

    def test_inactive_catalog_is_left_out(self, promotion_factory, catalog_factory):
        promotion_factory(catalog=catalog_factory(is_active=False))
        assert current() is None

    @pytest.mark.parametrize("product_kwargs", [
        {"is_active": False},
        {"valid_from": shop_today() + DAY},
        {"valid_until": shop_today() - DAY, "valid_from": shop_today() - 2 * DAY},
    ], ids=["inactive", "not-yet-on-sale", "sale-over"])
    def test_product_not_in_the_shop_is_left_out(self, promotion_factory, product_factory, product_kwargs):
        promotion_factory(catalog=None, product=product_factory(**product_kwargs))
        assert current() is None

    def test_product_on_sale_counts(self, promotion_factory, product):
        promotion = promotion_factory(catalog=None, product=product)
        assert current() == promotion

    def test_lowest_sort_order_wins_then_newest(self, promotion_factory, catalog_factory):
        promotion_factory(sort_order=2)
        older = promotion_factory(sort_order=1)
        newer = promotion_factory(sort_order=1)
        promotion_factory(sort_order=0, catalog=catalog_factory(is_active=False))  # can't show

        assert current() == newer
        newer.is_active = False
        newer.save()
        assert current() == older


class TestStaffEdits:
    def test_create_update_and_turn_off(self, staff_user, catalog, product, image_file):
        service = PromotionService()
        data = {"title": "Eid", "text": "", "button_label": "Shop", "catalog": catalog, "product": None,
                "image": None, "image_alt": "", "starts_at": shop_today(), "ends_at": None, "sort_order": 0,
                "is_active": True}
        promotion = service.create_promotion(dict(data), staff_user)
        assert (promotion.created_by, promotion.image.name) == (staff_user, "")

        service.update_promotion(promotion, {**data, "catalog": None, "product": product,
                                             "image": image_file("hero.png")}, staff_user)
        promotion.refresh_from_db()
        assert (promotion.target, promotion.image.name) == (product, f"promotions/{promotion.code}/hero.webp")

        service.update_promotion(promotion, {**data, "image": False}, staff_user)
        promotion.refresh_from_db()
        assert promotion.image.name == "" and promotion.target == catalog

        service.set_active(promotion, False, staff_user)
        promotion.refresh_from_db()
        assert not promotion.is_active and promotion.updated_by == staff_user


@pytest.fixture
def staff_user(django_user_model):
    return django_user_model.objects.create_user("01711111111", "pass-for-tests-1", is_staff=True)
