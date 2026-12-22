from datetime import timedelta

import pytest
from django.test import Client
from django.urls import reverse

from catalogs.tests.factories import CatalogFactory
from common.dates import NO_END_DAY, shop_today
from products.tests.factories import ProductFactory
from promotions.models import Promotion
from promotions.tests.factories import PromotionFactory

pytestmark = pytest.mark.django_db


def url(name, **kwargs):
    return reverse(f"dashboard:{name}", kwargs=kwargs)


def form_data(**overrides):
    data = {"title": "Eid collection", "text": "New in", "button_label": "Shop now", "link_type": "catalog",
            "catalog": "", "product": "", "image_alt": "", "starts_at": f"{shop_today():%Y-%m-%d}",
            "ends_at": "", "sort_order": 0, "is_active": "on"}
    data.update(overrides)
    return data


class TestAccess:
    @pytest.mark.parametrize("name", ["promotion-list", "promotion-new"])
    def test_only_staff(self, client, make_user, name):
        assert client.get(url(name))["Location"].startswith(url("login"))
        client.force_login(make_user(is_staff=False))
        assert client.get(url(name))["Location"] == url("login")

    def test_a_new_promotion_runs_to_the_no_end_day_by_default(self, staff_client):
        content = staff_client.get(url("promotion-new")).content.decode()

        assert f'name="ends_at" value="{NO_END_DAY:%Y-%m-%d}"' in content

    def test_turning_on_or_off_needs_staff(self, make_user):
        promotion = PromotionFactory()
        client = Client()
        client.force_login(make_user(is_staff=False))
        response = client.post(url("promotion-active", code=promotion.code), {"active": "off"})
        assert response["Location"] == url("login")
        promotion.refresh_from_db()
        assert promotion.is_active


class TestList:
    def test_statuses_and_the_one_shown(self, staff_client):
        today = shop_today()
        live = PromotionFactory(title="Live one", sort_order=0)
        PromotionFactory(title="Second", sort_order=1)
        PromotionFactory(title="Later", starts_at=today + timedelta(days=2))
        PromotionFactory(title="Over", starts_at=today - timedelta(days=5), ends_at=today - timedelta(days=1))
        PromotionFactory(title="Off", is_active=False)
        PromotionFactory(title="Hidden target", catalog=CatalogFactory(is_active=False))

        response = staff_client.get(url("promotion-list"))

        rows = {p.title: (p.status, p.is_shown, p.target_hidden) for p in response.context["page"]}
        assert rows == {
            "Live one": ("live", True, False), "Second": ("live", False, False),
            "Later": ("scheduled", False, False), "Over": ("ended", False, False),
            "Off": ("off", False, False), "Hidden target": ("live", False, True),
        }
        assert live.code in response.content.decode()
        assert "Showing in the shop now" in response.content.decode()

    def test_turn_off_and_on(self, staff, staff_client):
        promotion = PromotionFactory()
        response = staff_client.post(url("promotion-active", code=promotion.code), {"active": "off"})
        promotion.refresh_from_db()
        assert response["Location"] == url("promotion-list")
        assert (promotion.is_active, promotion.updated_by) == (False, staff)

        staff_client.post(url("promotion-active", code=promotion.code), {"active": "on"})
        promotion.refresh_from_db()
        assert promotion.is_active


class TestCreateAndEdit:
    def test_create_linking_a_catalog(self, staff, staff_client):
        catalog = CatalogFactory(code="eid")
        response = staff_client.post(url("promotion-new"), form_data(catalog=catalog.pk, product="ignored"))

        promotion = Promotion.objects.get()
        assert response["Location"] == url("promotion-list")
        assert (promotion.catalog, promotion.product, promotion.created_by) == (catalog, None, staff)
        assert promotion.ends_at is None

    def test_create_linking_a_product_with_an_image(self, staff_client, image_file):
        product = ProductFactory(code="saree-red")
        CatalogFactory()
        staff_client.post(url("promotion-new"), form_data(link_type="product", product="saree-red",
                                                          image=image_file("hero.png"), image_alt="Saree"))

        promotion = Promotion.objects.get()
        assert (promotion.product, promotion.catalog, promotion.image_alt) == (product, None, "Saree")
        assert promotion.image.name == f"promotions/{promotion.code}/hero.webp"

    @pytest.mark.parametrize("overrides, field", [
        ({"link_type": "catalog"}, "catalog"),
        ({"link_type": "product"}, "product"),
        ({"link_type": "product", "product": "no-such-code"}, "product"),
        ({"link_type": "elsewhere"}, "link_type"),
        ({"title": ""}, "title"),
        ({"button_label": ""}, "button_label"),
        ({"starts_at": ""}, "starts_at"),
        ({"ends_at": f"{shop_today() - timedelta(days=1):%Y-%m-%d}"}, "ends_at"),
    ])
    def test_invalid_forms_are_refused(self, staff_client, overrides, field):
        response = staff_client.post(url("promotion-new"), form_data(**overrides))
        assert response.status_code == 200
        assert field in response.context["form"].errors
        assert not Promotion.objects.exists()

    def test_bad_image_is_refused(self, staff_client):
        from django.core.files.uploadedfile import SimpleUploadedFile
        catalog = CatalogFactory()
        fake = SimpleUploadedFile("hero.png", b"not an image", content_type="image/png")
        response = staff_client.post(url("promotion-new"), form_data(catalog=catalog.pk, image=fake))
        assert "image" in response.context["form"].errors
        assert not Promotion.objects.exists()

    def test_edit_switches_the_target_and_removes_the_image(self, staff, staff_client, image_file):
        promotion = PromotionFactory(image=image_file("hero.png"))
        product = ProductFactory(code="saree-red")

        page = staff_client.get(url("promotion-detail", code=promotion.code))
        assert page.context["form"]["link_type"].value() == "catalog"

        staff_client.post(url("promotion-detail", code=promotion.code),
                          form_data(link_type="product", product="saree-red", catalog=promotion.catalog_id,
                                    **{"image-clear": "on"}))
        promotion.refresh_from_db()
        assert (promotion.product, promotion.catalog, promotion.image.name) == (product, None, "")
        assert promotion.updated_by == staff

    def test_edit_keeps_the_image_when_none_is_sent(self, staff_client, image_file):
        promotion = PromotionFactory(image=image_file("hero.png"))
        name = promotion.image.name
        staff_client.post(url("promotion-detail", code=promotion.code),
                          form_data(catalog=promotion.catalog_id, title="New title"))
        promotion.refresh_from_db()
        assert (promotion.title, promotion.image.name) == ("New title", name)

    def test_product_search_keeps_the_ticked_one(self, staff_client, htmx):
        ProductFactory(code="saree-red", name="Red saree")
        ProductFactory(code="saree-blue", name="Blue saree")
        ProductFactory(code="kurta", name="Kurta")

        response = staff_client.get(url("promotion-new"), {"search": "saree", "product": "saree-red"}, **htmx)

        assert response.templates[0].name == "dashboard/partials/promotion_products.html"
        assert response.context["selected_product"].code == "saree-red"
        assert [p.code for p in response.context["candidates"]] == ["saree-blue"]

    def test_product_search_without_htmx_renders_the_page(self, staff_client):
        ProductFactory(code="saree-red", name="Red saree")
        response = staff_client.get(url("promotion-new"), {"search": "saree"})
        assert response.templates[0].name == "dashboard/promotion_form.html"
        assert [p.code for p in response.context["candidates"]] == ["saree-red"]

    def test_unknown_promotion_is_404(self, staff_client):
        assert staff_client.get(url("promotion-detail", code="nope")).status_code == 404
