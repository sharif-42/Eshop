from datetime import timedelta

import pytest
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction

from common.dates import shop_today
from promotions.models import Promotion

pytestmark = pytest.mark.django_db


class TestPromotionModel:
    def test_code_is_generated_and_kept(self, promotion_factory):
        promotion = promotion_factory()
        code = promotion.code
        promotion.title = "Changed"
        promotion.save()
        assert len(code) == 10 and promotion.code == code

    def test_links_to_a_product_alone(self, promotion_factory, product):
        promotion = promotion_factory(catalog=None, product=product)
        assert (promotion.link_type, promotion.target) == ("product", product)

    @pytest.mark.parametrize("both", [True, False])
    def test_needs_exactly_one_target(self, promotion_factory, catalog, product, both):
        with pytest.raises(ValidationError, match="one catalog or one product"):
            promotion_factory(catalog=catalog if both else None, product=product if both else None)
        assert not Promotion.objects.exists()

    def test_database_refuses_two_targets_on_a_bulk_path(self, promotion_factory, product):
        promotion = promotion_factory()
        with pytest.raises(IntegrityError), transaction.atomic():
            Promotion.objects.filter(pk=promotion.pk).update(product=product)

    def test_last_day_may_equal_but_not_precede_the_first(self, promotion_factory):
        today = shop_today()
        promotion_factory(starts_at=today, ends_at=today)
        with pytest.raises(ValidationError, match="before the first day"):
            promotion_factory(starts_at=today, ends_at=today - timedelta(days=1))
        assert Promotion.objects.count() == 1

    def test_image_goes_under_the_promotions_code(self, promotion_factory, image_file):
        promotion = promotion_factory(image=image_file("hero.png"))
        assert promotion.image.name == f"promotions/{promotion.code}/hero.webp"

    def test_replaced_and_deleted_images_lose_their_files(self, promotion_factory, image_file,
                                                         django_capture_on_commit_callbacks):
        promotion = promotion_factory(image=image_file("first.png"))
        storage, first = promotion.image.storage, promotion.image.name

        with django_capture_on_commit_callbacks(execute=True):
            promotion.image = image_file("second.png")
            promotion.save()
        second = promotion.image.name
        assert not storage.exists(first) and storage.exists(second)

        with django_capture_on_commit_callbacks(execute=True):
            promotion.delete()
        assert not storage.exists(second)
