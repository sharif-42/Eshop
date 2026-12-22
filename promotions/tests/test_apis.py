import pytest
from django.conf import settings
from django.urls import reverse
from rest_framework.test import APIClient

pytestmark = pytest.mark.django_db

CURRENT_URL = reverse(f"{settings.API_VERSION_NAMESPACE}:promotions:promotion-current")


class TestCurrentPromotionAPI:
    def test_url(self):
        assert CURRENT_URL == "/api/v1/promotions/current/"

    def test_null_when_nothing_is_live(self, promotion_factory):
        promotion_factory(is_active=False)
        response = APIClient().get(CURRENT_URL)
        assert response.status_code == 200
        assert response.json() == {"promotion": None}

    def test_catalog_promotion_without_image(self, promotion_factory, catalog_factory):
        promotion_factory(title="Eid collection", text="New in", button_label="Shop now",
                          catalog=catalog_factory(code="eid"))
        assert APIClient().get(CURRENT_URL).json() == {"promotion": {
            "title": "Eid collection", "text": "New in", "button_label": "Shop now",
            "link": {"type": "catalog", "code": "eid"}, "image": None,
        }}

    def test_product_promotion_with_image_and_absolute_url(self, promotion_factory, product_factory, image_file):
        promotion = promotion_factory(title="Red saree", catalog=None, product=product_factory(code="saree-red"),
                                      image=image_file("hero.png"), image_alt="A red saree")
        body = APIClient().get(CURRENT_URL).json()
        assert body == {"promotion": {
            "title": "Red saree", "text": "", "button_label": "Shop now",
            "link": {"type": "product", "code": "saree-red"},
            "image": {"url": f"http://testserver/media/promotions/{promotion.code}/hero.webp", "alt": "A red saree"},
        }}

    def test_needs_no_login(self, promotion_factory):
        promotion_factory()
        assert APIClient().get(CURRENT_URL).status_code == 200
