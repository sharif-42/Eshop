import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client
from django.urls import reverse

from catalogs.models import Catalog, CatalogImage, CatalogProduct
from catalogs.tests.factories import CatalogFactory, CatalogImageFactory
from products.tests.factories import ProductFactory

pytestmark = pytest.mark.django_db


def url(name, **kwargs):
    return reverse(f"dashboard:{name}", kwargs=kwargs)


class TestCatalogs:
    def test_create_then_code_is_fixed(self, staff, staff_client):
        response = staff_client.post(url("catalog-new"), {"name": "Laptops", "code": "laptops", "sort_order": 2,
                                                          "is_active": "on"})
        catalog = Catalog.objects.get(code="laptops")
        assert response["Location"] == url("catalog-detail", code="laptops")
        assert catalog.created_by == staff

        staff_client.post(url("catalog-detail", code="laptops"), {"name": "Notebooks", "code": "other",
                                                                   "sort_order": 1})
        catalog.refresh_from_db()
        assert (catalog.name, catalog.code, catalog.is_active) == ("Notebooks", "laptops", False)

    @pytest.mark.parametrize("code", ["new", "has,comma", "taken"])
    def test_reserved_malformed_and_taken_codes_are_refused(self, staff_client, code):
        CatalogFactory(code="taken")
        staff_client.post(url("catalog-new"), {"name": "X", "code": code, "sort_order": 0})
        assert Catalog.objects.count() == 1

    def test_search_offers_only_products_outside_the_catalog_then_add_and_remove(self, staff_client, htmx):
        catalog = CatalogFactory(code="eid")
        inside = ProductFactory(code="saree-red", name="Red saree")
        ProductFactory(code="saree-blue", name="Blue saree")
        CatalogProduct.objects.create(catalog=catalog, product=inside)

        found = staff_client.get(url("catalog-products", code="eid"), {"search": "saree"}, **htmx)
        assert [product.code for product in found.context["candidates"]] == ["saree-blue"]

        staff_client.post(url("catalog-products", code="eid"), {"product": "saree-blue"}, **htmx)
        staff_client.post(url("catalog-product-remove", code="eid", product_code="saree-red"), **htmx)
        assert list(catalog.catalog_products.values_list("product__code", flat=True)) == ["saree-blue"]

    @pytest.mark.parametrize("name, label", [("catalog-detail", "Details"), ("catalog-products", "Products"),
                                                    ("catalog-images", "Images")])
    def test_each_tab_has_its_own_url_and_htmx_gets_only_the_tab(self, staff_client, htmx, name, label):
        CatalogFactory(code="eid", name="Eid")
        current = f'aria-current="page">{label}</a>'

        page = staff_client.get(url(name, code="eid")).content.decode()
        assert current in page and 'class="page-header"' in page

        tab = staff_client.get(url(name, code="eid"), **htmx).content.decode()
        assert current in tab and f'data-title="{label} · Eid' in tab
        assert 'class="page-header"' not in tab

    def test_saving_details_with_htmx_returns_the_section_and_the_header(self, staff_client, htmx):
        CatalogFactory(code="eid", name="Eid", sort_order=0)

        response = staff_client.post(url("catalog-detail", code="eid"),
                                     {"name": "Eid sale", "sort_order": 3, "description": ""}, **htmx)

        content = response.content.decode()
        assert "Saved." in content
        assert 'id="catalog-header" hx-swap-oob="true"' in content and "<h1>Eid sale</h1>" in content
        catalog = Catalog.objects.get(code="eid")
        assert (catalog.name, catalog.sort_order, catalog.is_active) == ("Eid sale", 3, False)


class TestCatalogImages:
    def test_only_staff_see_or_change_the_images(self, make_user, htmx, image_file):
        catalog = CatalogFactory(code="eid")
        image = CatalogImageFactory(catalog=catalog)
        customer = Client()
        customer.force_login(make_user(phone_number="01722222222"))

        assert customer.get(url("catalog-images", code="eid"))["Location"].startswith(reverse("dashboard:login"))
        customer.post(url("catalog-images", code="eid"), {"images": [image_file()]}, **htmx)
        customer.post(url("catalog-image-delete", code="eid", image_id=image.pk), **htmx)

        assert list(CatalogImage.objects.all()) == [image]

    def test_the_tab_loads_as_a_whole_page_with_the_upload_form(self, staff_client):
        CatalogImageFactory(catalog=CatalogFactory(code="eid", name="Eid"), alt_text="Eid banner")

        content = staff_client.get(url("catalog-images", code="eid")).content.decode()

        assert 'class="page-header"' in content and 'id="catalog-images"' in content
        assert "Eid banner" in content and 'enctype="multipart/form-data"' in content

    def test_uploads_go_last_and_moving_one_up_makes_it_first(self, staff_client, htmx, image_file):
        catalog = CatalogFactory(code="eid")
        first = CatalogImageFactory(catalog=catalog, sort_order=0)

        response = staff_client.post(url("catalog-images", code="eid"), {"images": [image_file("side.png")]}, **htmx)
        added = CatalogImage.objects.exclude(pk=first.pk).get()
        assert "Added 1 image." in response.content.decode()
        assert 'class="page-header"' not in response.content.decode()
        assert added.image.name == "catalogs/eid/side.webp"
        assert list(catalog.images.values_list("pk", flat=True)) == [first.pk, added.pk]

        staff_client.post(url("catalog-image-move", code="eid", image_id=added.pk), {"direction": "up"}, **htmx)
        assert list(catalog.images.values_list("pk", flat=True)) == [added.pk, first.pk]

    def test_a_file_that_is_not_an_image_is_refused_by_name(self, staff_client, htmx):
        CatalogFactory(code="eid")
        not_an_image = SimpleUploadedFile("notes.png", b"plain text", content_type="image/png")

        response = staff_client.post(url("catalog-images", code="eid"), {"images": [not_an_image]}, **htmx)

        assert "Nothing uploaded." in response.content.decode() and "notes.png" in response.content.decode()
        assert not CatalogImage.objects.exists()

    def test_a_plain_upload_redirects_back_to_the_tab(self, staff_client, image_file):
        CatalogFactory(code="eid")

        response = staff_client.post(url("catalog-images", code="eid"), {"images": [image_file()]})

        assert response["Location"] == url("catalog-images", code="eid")
        assert CatalogImage.objects.count() == 1

    def test_alt_text_is_saved_and_an_error_reopens_its_dialog(self, staff_client, htmx):
        image = CatalogImageFactory(catalog=CatalogFactory(code="eid"))
        edit = url("catalog-image-update", code="eid", image_id=image.pk)

        staff_client.post(edit, {f"image-{image.pk}-alt_text": "Eid collection"}, **htmx)
        image.refresh_from_db()
        assert image.alt_text == "Eid collection"

        response = staff_client.post(edit, {f"image-{image.pk}-alt_text": "x" * 300}, **htmx)
        assert f'id="image-{image.pk}" aria-labelledby="image-{image.pk}-title" data-show' in response.content.decode()

    def test_delete_removes_the_image_and_another_catalogs_image_is_not_found(self, staff_client, htmx):
        image = CatalogImageFactory(catalog=CatalogFactory(code="eid"))
        other = CatalogImageFactory(catalog=CatalogFactory(code="winter"))

        response = staff_client.post(url("catalog-image-delete", code="eid", image_id=image.pk), **htmx)
        assert "Image deleted." in response.content.decode()

        assert staff_client.post(url("catalog-image-delete", code="eid", image_id=other.pk), **htmx).status_code == 404
        assert list(CatalogImage.objects.all()) == [other]
