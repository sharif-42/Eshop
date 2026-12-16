from datetime import timedelta
from decimal import Decimal

import pytest
from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse
from django.utils import timezone

from catalogs.tests.factories import CatalogFactory
from inventory.models import StockMovement
from prices.tests.factories import PriceFactory
from products.models import AttributeValue, Product, ProductImage, ProductVariant
from products.services import ProductService
from products.services.product_service import product_cache_key
from products.tests.factories import ProductFactory, ProductImageFactory, default_variant
from products.tests.test_variants import add_options, attribute_values, variant

pytestmark = pytest.mark.django_db


def url(name, **kwargs):
    return reverse(f"dashboard:{name}", kwargs=kwargs)


def product_data(**changes):
    data = {
        "code": "kettle-17", "name": "Electric kettle", "short_description": "", "long_description": "",
        "default_price": "1850", "valid_from": "2026-01-01T09:00", "valid_until": "2030-01-01T09:00",
        "track_stock": "on", "is_active": "on",
    }
    data.update(changes)
    return data


class TestProducts:
    def test_create_makes_the_default_variant_and_reads_dates_in_dhaka_time(self, staff, staff_client):
        catalog = CatalogFactory()
        response = staff_client.post(url("product-new"), product_data(catalogs=[catalog.pk]))

        product = Product.objects.get(code="kettle-17")
        assert response["Location"] == url("product-detail", code="kettle-17")
        assert default_variant(product).is_active
        assert product.created_by == staff
        assert list(product.catalog_products.values_list("catalog_id", flat=True)) == [catalog.pk]
        assert product.valid_from.astimezone(timezone.UTC).hour == 3  # 09:00 in Dhaka (+6)

    @pytest.mark.parametrize("code", ["new", "filters", "has space"])
    def test_reserved_and_malformed_codes_are_refused(self, staff_client, code):
        staff_client.post(url("product-new"), product_data(code=code))
        assert not Product.objects.exists()

    def test_a_code_used_by_a_variant_is_refused(self, staff_client):
        shirt = ProductFactory(code="shirt")
        add_options(shirt, Size=["M"])
        staff_client.post(url("product-new"), product_data(code="shirt-m"))
        assert not Product.objects.filter(code="shirt-m").exists()

    def test_editing_keeps_the_code_and_clears_the_cached_product(self, staff_client, htmx):
        product = ProductFactory(code="kettle-17", name="Old name")
        ProductService().get_product_by_code("kettle-17", use_cache=True)
        assert cache.get(product_cache_key("kettle-17")) is not None

        response = staff_client.post(url("product-details", code="kettle-17"),
                                     product_data(code="changed", name="New name"), **htmx)

        product.refresh_from_db()
        assert (product.code, product.name) == ("kettle-17", "New name")
        assert cache.get(product_cache_key("kettle-17")) is None
        assert 'hx-swap-oob="true"' in response.content.decode()  # the page title follows

    def test_list_filters_by_status_and_search(self, staff_client):
        ProductFactory(name="Cotton panjabi", code="panjabi")
        ProductFactory(name="Kettle", code="kettle", is_active=False)
        ProductFactory(name="Cotton saree", code="saree", valid_from=timezone.now() + timedelta(days=3),
                       valid_until=timezone.now() + timedelta(days=9))

        response = staff_client.get(url("product-list"), {"search": "cotton", "status": "active"})

        assert [product.code for product in response.context["page"]] == ["panjabi"]


class TestProductList:
    def test_summary_cards_and_stock_filter_agree(self, staff_client, htmx):
        ProductFactory(code="low", track_stock=True, stock=2)
        ProductFactory(code="empty", track_stock=True, stock=0)
        ProductFactory(code="plenty", track_stock=True, stock=50)
        ProductFactory(code="service")  # untracked: never low or out
        ProductFactory(code="pre", track_stock=True, stock=0, pre_order=True)  # orderable when empty
        ProductFactory(code="hidden", track_stock=True, stock=0, is_active=False)  # not on sale

        summary = staff_client.get(url("product-list")).context["summary"]
        assert (summary["total"], summary["on_sale"], summary["low"], summary["out"]) == (6, 5, 1, 1)

        def codes(**params):
            page = staff_client.get(url("product-list"), {"status": "active", **params}, **htmx).context["page"]
            return {product.code for product in page}

        assert codes(stock="low") == {"low"}
        assert codes(stock="out") == {"empty"}

    def test_pages_hold_20_products(self, staff_client, htmx):
        ProductFactory.create_batch(45)

        def page(number):
            return staff_client.get(url("product-list"), {"page": number}, **htmx).context["page"]

        assert [len(page(n)) for n in (1, 2, 3)] == [20, 20, 5]
        assert page(99).number == 3  # past the end: the last page
        assert 'href="?page=3"' in staff_client.get(url("product-list"), **htmx).content.decode()

    def test_variant_count_leaves_out_inactive_variants(self, staff_client, htmx):
        shirt = ProductFactory(code="shirt")
        add_options(shirt, Size=["S", "M", "L"])  # the default variant is turned off
        ProductVariant.objects.filter(code="shirt-l").update(is_active=False)

        page = staff_client.get(url("product-list"), **htmx).context["page"]
        assert page[0].variant_count == 2

    def test_valid_period_is_shown_in_dhaka_time(self, staff_client):
        ProductFactory(valid_from=timezone.datetime(2026, 1, 1, 3, 0, tzinfo=timezone.UTC),
                       valid_until=timezone.datetime(2030, 6, 30, 18, 0, tzinfo=timezone.UTC))
        content = staff_client.get(url("product-list")).content.decode()
        assert '1 Jan 2026<span class="muted">09:00</span>' in content
        assert '1 Jul 2030<span class="muted">00:00</span>' in content


class TestOptionsAndVariants:
    def test_saving_options_creates_variants_and_removing_a_value_turns_its_variants_off(self, staff_client, htmx):
        shirt = ProductFactory(code="shirt", track_stock=True)
        s, m = attribute_values("Size", ["S", "M"])
        red, = attribute_values("Colour", ["Red"], position=1)
        options = url("product-options", code="shirt")

        response = staff_client.post(options, {f"attribute_{s.attribute_id}": [s.pk, m.pk],
                                               f"attribute_{red.attribute_id}": [red.pk]}, **htmx)
        assert "Created 2 variants with stock 0" in response.content.decode()
        assert set(shirt.variants.filter(is_active=True).values_list("name", flat=True)) == {"S / Red", "M / Red"}

        staff_client.post(options, {f"attribute_{s.attribute_id}": [m.pk],
                                    f"attribute_{red.attribute_id}": [red.pk]}, **htmx)
        assert list(shirt.variants.filter(is_active=True).values_list("name", flat=True)) == ["M / Red"]

    def test_more_than_100_combinations_is_refused(self, staff_client, htmx):
        ProductFactory(code="shirt")
        sizes = attribute_values("Size", [str(n) for n in range(11)])
        colours = attribute_values("Colour", [str(n) for n in range(10)], position=1)

        response = staff_client.post(url("product-options", code="shirt"), {
            f"attribute_{sizes[0].attribute_id}": [value.pk for value in sizes],
            f"attribute_{colours[0].attribute_id}": [value.pk for value in colours]}, **htmx)

        assert "110 combinations" in response.content.decode()
        assert ProductVariant.objects.filter(product__code="shirt").count() == 1

    def test_a_variant_whose_value_is_no_longer_offered_stays_off(self, staff_client, htmx):
        shirt = ProductFactory(code="shirt")
        add_options(shirt, Size=["S", "M"])
        small = variant(shirt, "S")
        shirt.product_attributes.get().values.remove(AttributeValue.objects.get(value="S"))
        staff_client.post(url("product-options", code="shirt"),
                          {f"attribute_{small.attribute_values.get().attribute_id}": [
                              AttributeValue.objects.get(value="M").pk]}, **htmx)

        response = staff_client.post(url("variant-update", code="shirt", variant_code=small.code),
                                     {"is_active": "on", "sort_order": "0"}, **htmx)

        small.refresh_from_db()
        assert not small.is_active
        assert "can&#x27;t be turned on" in response.content.decode()


class TestStock:
    def test_a_change_writes_a_movement_with_the_staff_user(self, staff, staff_client, htmx):
        kettle = ProductFactory(code="kettle", track_stock=True, stock=3)
        default = default_variant(kettle)

        staff_client.post(url("stock-change", code="kettle", variant_code=default.code), {
            f"stock-{default.pk}-change": "5", f"stock-{default.pk}-reason": "restock",
            f"stock-{default.pk}-note": "Delivery"}, **htmx)

        movement = StockMovement.objects.get()
        assert (movement.change, movement.stock_after, movement.created_by, movement.note) == (5, 8, staff, "Delivery")

    def test_stock_can_not_go_below_zero_and_the_dialog_reopens_with_the_error(self, staff_client, htmx):
        kettle = ProductFactory(code="kettle", track_stock=True, stock=2)
        default = default_variant(kettle)

        response = staff_client.post(url("stock-change", code="kettle", variant_code=default.code), {
            f"stock-{default.pk}-change": "-3", f"stock-{default.pk}-reason": "adjustment"}, **htmx)

        content = response.content.decode()
        assert "Stock can&#x27;t go below 0 (now 2)." in content
        assert f'id="stock-{default.pk}" aria-labelledby="stock-{default.pk}-title" data-show' in content
        assert not StockMovement.objects.exists()


class TestImages:
    def test_a_file_that_is_not_an_image_is_refused_by_name(self, staff_client, htmx):
        ProductFactory(code="kettle")
        not_an_image = SimpleUploadedFile("notes.png", b"plain text", content_type="image/png")

        response = staff_client.post(url("image-upload", code="kettle"), {"images": [not_an_image]}, **htmx)

        assert "notes.png" in response.content.decode()
        assert not ProductImage.objects.exists()

    def test_uploads_go_last_and_moving_one_up_makes_it_the_main_image(self, staff_client, htmx, image_file):
        kettle = ProductFactory(code="kettle")
        first = ProductImageFactory(product=kettle, sort_order=0)

        staff_client.post(url("image-upload", code="kettle"), {"images": [image_file("side.png")]}, **htmx)
        added = ProductImage.objects.exclude(pk=first.pk).get()
        assert list(kettle.images.values_list("pk", flat=True)) == [first.pk, added.pk]

        staff_client.post(url("image-move", code="kettle", image_id=added.pk), {"direction": "up"}, **htmx)
        assert list(kettle.images.values_list("pk", flat=True)) == [added.pk, first.pk]


class TestPrices:
    def test_an_overlapping_window_is_refused_with_the_reason(self, staff_client, htmx):
        kettle = ProductFactory(code="kettle")
        now = timezone.now()
        PriceFactory(product=kettle, amount=Decimal("90"), valid_from=now, valid_until=now + timedelta(days=10))

        response = staff_client.post(url("price-create", code="kettle"), {
            "amount": "80", "valid_from": (now + timedelta(days=2)).strftime("%Y-%m-%dT%H:%M"),
            "valid_until": (now + timedelta(days=20)).strftime("%Y-%m-%dT%H:%M")}, **htmx)

        assert "already has an active price that overlaps" in response.content.decode()
        assert kettle.prices.count() == 1
