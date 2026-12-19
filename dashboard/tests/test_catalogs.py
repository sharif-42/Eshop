import pytest
from django.urls import reverse

from catalogs.models import Catalog, CatalogProduct
from catalogs.tests.factories import CatalogFactory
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

    @pytest.mark.parametrize("name, label", [("catalog-detail", "Details"), ("catalog-products", "Products")])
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
