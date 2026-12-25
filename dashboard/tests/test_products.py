from datetime import date, timedelta
from decimal import Decimal

import pytest
from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse

from catalogs.tests.factories import CatalogFactory
from common.dates import NO_END_DAY, shop_today
from inventory.models import StockMovement
from prices.tests.factories import PriceFactory
from products.models import Attribute, AttributeValue, Brand, Product, ProductImage, ProductVariant
from products.services import ProductService, VariantService
from products.services.product_service import product_cache_key
from products.tests.factories import BrandFactory, ProductFactory, ProductImageFactory, default_variant
from products.tests.test_variants import add_options, attribute_values, variant

pytestmark = pytest.mark.django_db


def url(name, **kwargs):
    return reverse(f"dashboard:{name}", kwargs=kwargs)


def product_data(**changes):
    data = {
        "code": "kettle-17", "name": "Electric kettle", "short_description": "", "long_description": "",
        "default_price": "1850", "valid_from": "2026-01-01", "valid_until": "2030-01-01",
        "track_stock": "on", "is_active": "on",
    }
    data.update(changes)
    return data


class TestProducts:
    def test_a_new_product_runs_to_the_no_end_day_by_default(self, staff_client):
        content = staff_client.get(url("product-new")).content.decode()

        assert f'name="valid_until" value="{NO_END_DAY:%Y-%m-%d}"' in content

    def test_create_makes_the_default_variant(self, staff, staff_client):
        catalog = CatalogFactory()
        response = staff_client.post(url("product-new"), product_data(catalogs=[catalog.pk]))

        product = Product.objects.get(code="kettle-17")
        assert response["Location"] == url("product-detail", code="kettle-17")
        assert default_variant(product).is_active
        assert product.created_by == staff
        assert list(product.catalog_products.values_list("catalog_id", flat=True)) == [catalog.pk]
        assert (product.valid_from, product.valid_until) == (date(2026, 1, 1), date(2030, 1, 1))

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
        ProductFactory(name="Cotton saree", code="saree", valid_from=shop_today() + timedelta(days=3),
                       valid_until=shop_today() + timedelta(days=9))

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

    def test_a_product_ending_today_is_still_on_sale(self, staff_client):
        ProductFactory(code="last-day", valid_from=date(2026, 1, 1), valid_until=shop_today())
        page = staff_client.get(url("product-list"), {"status": "active"}).context["page"]
        assert [product.code for product in page] == ["last-day"]


class TestProductTabs:
    @pytest.mark.parametrize("name, label", [
        ("product-detail", "Details"), ("product-specifications", "Specifications"), ("product-catalogs", "Catalogs"), ("product-options", "Options"), ("product-variants", "Variants"), ("product-stock", "Stock"),
        ("image-upload", "Images"), ("price-create", "Prices")])
    def test_each_tab_has_its_own_url_and_htmx_gets_only_the_tab(self, staff_client, htmx, name, label):
        ProductFactory(code="kettle", name="Kettle", track_stock=True)
        current = f'aria-current="page">{label}</a>'

        page = staff_client.get(url(name, code="kettle")).content.decode()
        assert current in page
        assert 'id="product-header"' in page

        tab = staff_client.get(url(name, code="kettle"), **htmx).content.decode()
        assert current in tab
        assert f'data-title="{label} · Kettle' in tab
        assert 'id="product-header"' not in tab

    def test_details_tab_sums_up_stock_images_and_says_when_it_leaves_the_shop(self, staff_client):
        kettle = ProductFactory(code="kettle", track_stock=True, stock=4, valid_until=shop_today())
        ProductImageFactory(product=kettle)

        content = staff_client.get(url("product-detail", code="kettle")).content.decode()

        assert f"On sale until {shop_today():%-d %b %Y}, the last day included." in content
        assert "4 in stock" in content and "1 variant on sale" in content and "1 image</a>" in content

        stock = staff_client.get(url("product-stock", code="kettle")).content.decode()
        assert "<dt>In stock</dt><dd>4</dd>" in stock

    def test_catalogs_are_saved_on_their_tab_and_saving_details_leaves_them(self, staff_client, htmx):
        kettle = ProductFactory(code="kettle-17")
        kitchen, gifts = CatalogFactory(), CatalogFactory()

        staff_client.post(url("product-catalogs", code="kettle-17"), {"catalogs": [kitchen.pk, gifts.pk]}, **htmx)
        staff_client.post(url("product-details", code="kettle-17"), product_data(), **htmx)

        assert set(kettle.catalog_products.values_list("catalog_id", flat=True)) == {kitchen.pk, gifts.pk}

    def test_a_plain_stock_change_returns_to_the_stock_tab(self, staff_client):
        kettle = ProductFactory(code="kettle", track_stock=True, stock=1)
        default = default_variant(kettle)

        response = staff_client.post(url("stock-change", code="kettle", variant_code=default.code), {
            f"stock-{default.pk}-quantity": "2", f"stock-{default.pk}-reason": "restock"})

        assert response["Location"] == url("product-stock", code="kettle")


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

    def test_attributes_without_values_point_to_adding_values_instead_of_an_empty_form(self, staff_client):
        ProductFactory(code="kettle")
        size = Attribute.objects.create(name="Size", code="size")

        content = staff_client.get(url("product-options", code="kettle")).content.decode()

        assert url("attribute-edit", code=size.code) in content
        assert "Save choices" not in content and "Sold as one item" in content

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
            f"stock-{default.pk}-quantity": "5", f"stock-{default.pk}-reason": "restock",
            f"stock-{default.pk}-note": "Delivery"}, **htmx)

        movement = StockMovement.objects.get()
        assert (movement.change, movement.stock_after, movement.created_by, movement.note) == (5, 8, staff, "Delivery")

    def test_stock_can_not_go_below_zero_and_the_dialog_reopens_with_the_error(self, staff_client, htmx):
        kettle = ProductFactory(code="kettle", track_stock=True, stock=2)
        default = default_variant(kettle)

        response = staff_client.post(url("stock-change", code="kettle", variant_code=default.code), {
            f"stock-{default.pk}-direction": "remove", f"stock-{default.pk}-quantity": "3", f"stock-{default.pk}-reason": "adjustment"}, **htmx)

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


    def test_an_image_edit_with_an_error_reopens_its_dialog(self, staff_client, htmx):
        image = ProductImageFactory(product=ProductFactory(code="kettle"))

        response = staff_client.post(url("image-update", code="kettle", image_id=image.pk),
                                     {f"image-{image.pk}-alt_text": "x" * 300}, **htmx)

        assert f'id="image-{image.pk}" aria-labelledby="image-{image.pk}-title" data-show' in response.content.decode()


class TestPrices:
    def test_editing_a_price_adds_a_new_one_and_turns_the_old_off(self, staff, staff_client, htmx):
        kettle = ProductFactory(code="kettle")
        today = shop_today()
        sale = PriceFactory(product=kettle, amount=Decimal("90"), valid_from=today, valid_until=today + timedelta(days=5))
        prefix = f"price-{sale.pk}"

        staff_client.post(url("price-update", code="kettle", price_id=sale.pk), {
            f"{prefix}-amount": "85", f"{prefix}-valid_from": f"{today:%Y-%m-%d}",
            f"{prefix}-valid_until": f"{today + timedelta(days=7):%Y-%m-%d}"}, **htmx)

        sale.refresh_from_db()
        assert (sale.amount, sale.valid_until, sale.is_active) == (Decimal("90"), today + timedelta(days=5), False)
        new = kettle.prices.get(is_active=True, valid_from=today)
        assert (new.amount, new.valid_until, new.created_by) == (Decimal("85"), today + timedelta(days=7), staff)
        assert sale.replaced_by == new

    def test_changing_from_a_date_cuts_the_price_short_in_place(self, staff, staff_client, htmx):
        kettle = ProductFactory(code="kettle", default_price=Decimal("1000"))
        today = shop_today()
        start, end = today + timedelta(days=2), today + timedelta(days=31)
        price = PriceFactory(product=kettle, amount=Decimal("1200"), valid_from=start, valid_until=end)
        prefix = f"change-{price.pk}"
        day = today + timedelta(days=12)

        refused = staff_client.post(url("price-change-from", code="kettle", price_id=price.pk), {
            f"{prefix}-day": f"{start:%Y-%m-%d}", f"{prefix}-amount": "1500",
            f"{prefix}-valid_until": f"{end:%Y-%m-%d}"}, **htmx).content.decode()
        assert "Pick a day from" in refused
        assert f'id="{prefix}" aria-labelledby="{prefix}-title" data-show' in refused

        staff_client.post(url("price-change-from", code="kettle", price_id=price.pk), {
            f"{prefix}-day": f"{day:%Y-%m-%d}", f"{prefix}-amount": "1500",
            f"{prefix}-valid_until": f"{end:%Y-%m-%d}"}, **htmx)

        price.refresh_from_db()
        assert (price.is_active, price.valid_until, price.planned_until) == (True, day - timedelta(days=1), end)
        assert list(kettle.prices.order_by("valid_from").values_list("amount", "valid_from", "valid_until")) == [
            (Decimal("1200"), start, day - timedelta(days=1)), (Decimal("1500"), day, end)]
        assert price.cut_by.amount == Decimal("1500")

    def test_a_replaced_price_cant_end_in_the_past(self, staff_client, htmx):
        kettle = ProductFactory(code="kettle")
        today = shop_today()
        price = PriceFactory(product=kettle, amount=Decimal("90"), valid_from=today - timedelta(days=5),
                             valid_until=today + timedelta(days=5))
        prefix = f"price-{price.pk}"

        refused = staff_client.post(url("price-update", code="kettle", price_id=price.pk), {
            f"{prefix}-amount": "90", f"{prefix}-valid_from": f"{price.valid_from:%Y-%m-%d}",
            f"{prefix}-valid_until": f"{today - timedelta(days=1):%Y-%m-%d}"}, **htmx).content.decode()

        assert "Can&#x27;t be in the past" in refused
        assert f'min="{today:%Y-%m-%d}"' in refused
        price.refresh_from_db()
        assert price.is_active and kettle.prices.count() == 1

    def test_the_list_shows_active_then_scheduled_then_inactive(self, staff_client, htmx):
        kettle = ProductFactory(code="kettle", default_price=Decimal("1000"))
        today = shop_today()
        running = PriceFactory(product=kettle, amount=Decimal("1200"), valid_from=today - timedelta(days=4),
                               valid_until=today + timedelta(days=20))
        PriceFactory(product=kettle, amount=Decimal("1500"), valid_from=today + timedelta(days=30),
                     valid_until=today + timedelta(days=40))
        PriceFactory(product=kettle, amount=Decimal("900"), valid_from=today - timedelta(days=30),
                     valid_until=today - timedelta(days=10))
        staff_client.post(url("price-deactivate", code="kettle", price_id=running.pk), **htmx)

        listed = staff_client.get(url("price-create", code="kettle")).context["price_list"]

        assert [(price.amount, price.list_state) for price in listed] == [
            (Decimal("1500"), "scheduled"), (Decimal("1200"), "inactive"), (Decimal("900"), "inactive")]
        running.refresh_from_db()
        assert running.deactivated_at is not None

    def test_an_ended_price_cant_be_edited(self, staff_client):
        kettle = ProductFactory(code="kettle")
        today = shop_today()
        ended = PriceFactory(product=kettle, valid_from=today - timedelta(days=9), valid_until=today - timedelta(days=2))

        response = staff_client.post(url("price-update", code="kettle", price_id=ended.pk), {
            f"price-{ended.pk}-amount": "1", f"price-{ended.pk}-valid_from": f"{today:%Y-%m-%d}",
            f"price-{ended.pk}-valid_until": f"{today:%Y-%m-%d}"})

        assert response.status_code == 404

    def test_a_new_price_inside_another_splits_it(self, staff_client, htmx):
        # 1200 for 1-31 (days from today), then 1500 for days 11-25: 1200 runs 1-10, 1500 11-25, 1200 again 26-31.
        kettle = ProductFactory(code="kettle")
        today = shop_today()
        day = lambda n: today + timedelta(days=n)  # noqa: E731
        old = PriceFactory(product=kettle, amount=Decimal("1200"), valid_from=day(1), valid_until=day(31))

        preview = staff_client.get(url("price-plan", code="kettle"), {
            "valid_from": f"{day(11):%Y-%m-%d}", "valid_until": f"{day(25):%Y-%m-%d}"}).content.decode()
        assert f"now ends on <strong>{day(10).day} {day(10):%b %Y}</strong>" in preview
        assert f"comes back from <strong>{day(26).day} {day(26):%b %Y}</strong>" in preview

        staff_client.post(url("price-create", code="kettle"), {
            "amount": "1500", "valid_from": f"{day(11):%Y-%m-%d}", "valid_until": f"{day(25):%Y-%m-%d}"}, **htmx)

        prices = list(kettle.prices.filter(is_active=True).order_by("valid_from"))
        assert [(p.amount, p.valid_from, p.valid_until) for p in prices] == [
            (Decimal("1200"), day(1), day(10)), (Decimal("1500"), day(11), day(25)), (Decimal("1200"), day(26), day(31))]
        assert prices[0].pk == old.pk and prices[0].planned_until == day(31) and prices[0].cut_by == prices[1]
        assert prices[2].continues == prices[0]

    def test_a_new_price_sharing_days_cant_start_in_the_past(self, staff_client, htmx):
        kettle = ProductFactory(code="kettle")
        today = shop_today()
        PriceFactory(product=kettle, amount=Decimal("90"), valid_from=today - timedelta(days=5),
                     valid_until=today + timedelta(days=10))

        response = staff_client.post(url("price-create", code="kettle"), {
            "amount": "80", "valid_from": f"{today - timedelta(days=1):%Y-%m-%d}",
            "valid_until": f"{today + timedelta(days=20):%Y-%m-%d}"}, **htmx)

        assert "must start today or later" in response.content.decode()
        assert 'id="price-add" aria-labelledby="price-add-title" data-show' in response.content.decode()
        assert kettle.prices.count() == 1

    def test_a_new_price_starts_the_day_after_the_last_running_one(self, staff_client):
        kettle = ProductFactory(code="kettle")
        today = shop_today()
        PriceFactory(product=kettle, valid_from=today, valid_until=today + timedelta(days=10))
        PriceFactory(product=kettle, valid_from=today + timedelta(days=20), valid_until=today + timedelta(days=25),
                     is_active=False)

        content = staff_client.get(url("price-create", code="kettle")).content.decode()

        assert f'name="valid_from" value="{today + timedelta(days=11):%Y-%m-%d}"' in content

    def test_a_new_price_ends_on_the_no_end_day_by_default(self, staff_client):
        ProductFactory(code="kettle")

        content = staff_client.get(url("price-create", code="kettle")).content.decode()

        assert f'name="valid_until" value="{NO_END_DAY:%Y-%m-%d}"' in content

    def test_a_price_with_no_end_shows_so_and_the_next_one_starts_today(self, staff_client):
        kettle = ProductFactory(code="kettle")
        today = shop_today()
        PriceFactory(product=kettle, valid_from=today, valid_until=NO_END_DAY)

        content = staff_client.get(url("price-create", code="kettle")).content.decode()

        assert '<dd class="small">No end</dd>' in content
        assert '<td class="nowrap">No end</td>' in content
        assert f'name="valid_from" value="{today:%Y-%m-%d}"' in content

    def test_a_window_shows_its_days_and_how_far_it_is_from_the_usual_price(self, staff_client):
        kettle = ProductFactory(code="kettle", default_price=Decimal("1000"), purchase_price=Decimal("800"))
        PriceFactory(product=kettle, amount=Decimal("850"), valid_from=shop_today(), valid_until=shop_today() + timedelta(days=6))

        content = staff_client.get(url("price-create", code="kettle")).content.decode()

        assert "15% off" in content
        assert '<td class="num">7 days</td>' in content
        assert "Until " in content and "7 days left, today included" in content
        assert "<dt>Purchase price</dt>" in content and "<dd>৳800.00</dd>" in content
        assert "Nothing planned" in content
        assert "5.9%" in content and "৳50.00" in content  # the 850 window's margin over the 800 purchase price
        assert "20.0% margin" in content  # the usual price's


class TestStockTab:
    def test_when_every_variant_is_off_it_says_nothing_can_be_bought_and_counts_the_units_left(self, staff_client):
        shirt = ProductFactory(code="shirt", track_stock=True, stock=4)
        variant_row = default_variant(shirt)
        ProductVariant.objects.filter(pk=variant_row.pk).update(is_active=False)

        content = staff_client.get(url("product-stock", code="shirt")).content.decode()

        assert "Nothing from this product can be bought." in content
        assert "1 still holds 4 units" in content


class TestVariantsTab:
    def test_variants_are_split_into_on_sale_and_turned_off_with_the_reason(self, staff_client):
        shirt = ProductFactory(code="shirt")
        add_options(shirt, Size=["S", "M"])
        shirt.product_attributes.get().values.remove(AttributeValue.objects.get(value="S"))
        VariantService().sync(shirt)

        content = staff_client.get(url("product-variants", code="shirt")).content.decode()

        assert "On sale <span class=\"count\">1 variant</span>" in content
        assert "S isn&#x27;t ticked." in content

    def test_a_variant_staff_turned_off_can_be_ticked_back_on(self, staff_client, htmx):
        shirt = ProductFactory(code="shirt")
        add_options(shirt, Size=["S", "M"])
        small = variant(shirt, "S")
        staff_client.post(url("variant-update", code="shirt", variant_code=small.code), {"sort_order": "0"}, **htmx)

        content = staff_client.get(url("product-variants", code="shirt")).content.decode()
        assert "Turned off by staff" in content

        staff_client.post(url("variant-update", code="shirt", variant_code=small.code),
                          {"is_active": "on", "sort_order": "0"}, **htmx)
        small.refresh_from_db()
        assert small.is_active and not small.off_by_staff

    def test_moving_a_variant_that_lost_a_value_still_lets_it_come_back(self, staff_client, htmx):
        shirt = ProductFactory(code="shirt")
        add_options(shirt, Size=["S", "M"])
        size = shirt.product_attributes.get()
        small_value = AttributeValue.objects.get(value="S")
        size.values.remove(small_value)
        staff_client.post(url("product-options", code="shirt"), {f"attribute_{size.attribute_id}": [
            AttributeValue.objects.get(value="M").pk]}, **htmx)
        small = variant(shirt, "S")

        staff_client.post(url("variant-update", code="shirt", variant_code=small.code), {"sort_order": "5"}, **htmx)
        staff_client.post(url("product-options", code="shirt"), {f"attribute_{size.attribute_id}": [
            small_value.pk, AttributeValue.objects.get(value="M").pk]}, **htmx)

        small.refresh_from_db()
        assert small.is_active and small.sort_order == 5


def spec_post(rows, existing=()):
    """The spec sheet form as the page posts it: ``existing`` rows first (id, fields, delete), then new ones."""
    data = {"specs-TOTAL_FORMS": str(len(existing) + len(rows)), "specs-INITIAL_FORMS": str(len(existing)),
            "specs-MIN_NUM_FORMS": "0", "specs-MAX_NUM_FORMS": "1000"}
    for index, (row_id, fields, delete) in enumerate(existing):
        data.update({f"specs-{index}-id": str(row_id), **{f"specs-{index}-{key}": value for key, value in fields.items()}})
        if delete:
            data[f"specs-{index}-DELETE"] = "on"
    for offset, fields in enumerate(rows, start=len(existing)):
        data.update({f"specs-{offset}-{key}": value for key, value in fields.items()})
    return data


class TestSpecifications:
    def row(self, name, value, group="", sort_order="0"):
        return {"group": group, "name": name, "value": value, "sort_order": sort_order}

    def test_rows_are_added_and_blank_rows_skipped(self, staff_client, htmx):
        bag = ProductFactory(code="bag")
        response = staff_client.post(url("product-specifications", code="bag"), spec_post([
            self.row("Material", "Full-grain leather"),
            self.row("Dimensions", "38 × 28 × 14 cm", group="Size", sort_order="1"),
            {"group": "", "name": "", "value": "", "sort_order": "2"},
        ]), **htmx)

        assert "Specifications saved." in response.content.decode()
        assert list(bag.specifications.values_list("group", "name", "value")) == [
            ("", "Material", "Full-grain leather"), ("Size", "Dimensions", "38 × 28 × 14 cm")]

    def test_rows_are_changed_and_removed(self, staff_client):
        bag = ProductFactory(code="bag")
        material = bag.specifications.create(name="Material", value="PU", sort_order=0)
        weight = bag.specifications.create(name="Weight", value="1 kg", sort_order=1)

        response = staff_client.post(url("product-specifications", code="bag"), spec_post([], existing=[
            (material.pk, self.row("Material", "Full-grain leather"), False),
            (weight.pk, self.row("Weight", "1 kg", sort_order="1"), True),
        ]))

        assert response["Location"] == url("product-specifications", code="bag")
        assert list(bag.specifications.values_list("name", "value")) == [("Material", "Full-grain leather")]

    def test_a_row_without_a_value_saves_nothing(self, staff_client, htmx):
        bag = ProductFactory(code="bag")
        response = staff_client.post(url("product-specifications", code="bag"), spec_post([
            self.row("Material", "Leather"), self.row("Weight", "")]), **htmx)

        assert "Specifications not saved." in response.content.decode()
        assert not bag.specifications.exists()

    def test_another_products_row_cant_be_edited(self, staff_client):
        ProductFactory(code="bag")
        other = ProductFactory(code="shoe")
        row = other.specifications.create(name="Material", value="Suede")

        staff_client.post(url("product-specifications", code="bag"), spec_post([], existing=[
            (row.pk, self.row("Material", "Changed"), False)]))

        row.refresh_from_db()
        assert row.value == "Suede"


class TestBrands:
    def test_a_new_brand_gets_its_code_from_the_name(self, staff, staff_client):
        response = staff_client.post(url("brand-new"), {"name": "  Louis   Vuitton ", "code": "", "is_active": "on"})

        assert response["Location"] == url("brand-list")
        brand = Brand.objects.get()
        assert (brand.name, brand.code, brand.created_by) == ("Louis Vuitton", "louis-vuitton", staff)

    def test_a_name_used_by_another_brand_in_any_case_is_refused(self, staff_client):
        BrandFactory(name="Apple", code="apple")
        response = staff_client.post(url("brand-new"), {"name": "APPLE", "code": "apple-2", "is_active": "on"})

        assert "Another brand already has this name." in response.content.decode()
        assert Brand.objects.count() == 1

    @pytest.mark.parametrize("name, code", [("Pear", "apple"), ("Apple!", "")])  # typed, or made from the name
    def test_a_code_used_by_another_brand_is_refused(self, staff_client, name, code):
        BrandFactory(name="Apple", code="apple")
        response = staff_client.post(url("brand-new"), {"name": name, "code": code, "is_active": "on"})

        assert "Another brand already uses this code." in response.content.decode()
        assert Brand.objects.count() == 1

    def test_editing_keeps_the_code(self, staff_client):
        BrandFactory(name="Apple", code="apple")
        staff_client.post(url("brand-detail", code="apple"), {"name": "Apple Inc.", "code": "changed"})

        brand = Brand.objects.get()
        assert (brand.name, brand.code, brand.is_active) == ("Apple Inc.", "apple", False)

    def test_the_list_counts_products(self, staff_client):
        apple = BrandFactory(name="Apple", code="apple")
        ProductFactory(brand=apple)
        brands = staff_client.get(url("brand-list")).context["brands"]
        assert [(brand.name, brand.product_count) for brand in brands] == [("Apple", 1)]

    def test_a_product_is_given_a_brand_on_its_details(self, staff_client):
        apple = BrandFactory(name="Apple", code="apple")
        ProductFactory(code="kettle-17")
        staff_client.post(url("product-details", code="kettle-17"), product_data(brand=apple.pk))

        assert Product.objects.get(code="kettle-17").brand == apple
