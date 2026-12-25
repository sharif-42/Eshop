import pytest
from django.test import Client
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APIClient

from carts.models import Cart
from inventory.models import StockMovement
from locations.tests.factories import AreaFactory
from orders.constants import OrderStatus
from orders.models import Order
from orders.services import OrderService
from products.models import Attribute, AttributeValue, ProductAttribute, ProductVariant
from products.services import VariantService
from reviews.services import ReviewService
from users.models import Address

pytestmark = pytest.mark.django_db

ITEMS_URL = reverse("api/v1/:carts:cart-items")
CART_URL = reverse("api/v1/:carts:cart-details")
ORDERS_URL = reverse("api/v1/:orders:order-list")
LIST_URL = reverse("api/v1/:products:product-list")


def attribute_values(name, values, position=0):
    """The shop-wide attribute ``name`` with these values, in order (created if missing)."""
    attribute, _ = Attribute.objects.get_or_create(name=name, defaults={"sort_order": position})
    return [AttributeValue.objects.get_or_create(attribute=attribute, value=value, defaults={"sort_order": order})[0]
            for order, value in enumerate(values)]


def add_options(product, **options):
    """``add_options(shirt, Size=["S", "M"], Colour=["Red", "Blue"])``: offer those values, then sync."""
    for position, (name, values) in enumerate(options.items()):
        offered = attribute_values(name, values, position)
        ProductAttribute.objects.create(product=product, attribute=offered[0].attribute).values.set(offered)
    return VariantService().sync(product)


def variant(product, name):
    return ProductVariant.objects.get(product=product, name=name)


def set_stock(var, stock):
    ProductVariant.objects.filter(pk=var.pk).update(stock=stock)


def detail(product):
    return APIClient().get(reverse("api/v1/:products:product-details", kwargs={"code": product.code})).data


def client_for(user):
    client = APIClient()
    client.force_authenticate(user)
    return client


@pytest.fixture
def shirt(product_factory):
    product = product_factory(code="shirt", name="Shirt", track_stock=True)
    add_options(product, Size=["S", "M"], Colour=["Red", "Blue"])
    return product


@pytest.fixture
def user(django_user_model):
    return django_user_model.objects.create_user(phone_number="01711000031", password="test-pass")


class TestVariantRules:

    def test_options_make_one_variant_per_combination_and_hide_the_default(self, shirt):
        variants = ProductVariant.objects.filter(product=shirt)

        assert sorted(variants.filter(is_active=True).values_list("code", "name")) == [
            ("shirt-m-blue", "M / Blue"), ("shirt-m-red", "M / Red"), ("shirt-s-blue", "S / Blue"), ("shirt-s-red", "S / Red"),
        ]
        assert variants.get(is_default=True).is_active is False

    def test_sync_keeps_staff_choices_and_follows_value_changes(self, shirt):
        ProductVariant.objects.filter(product=shirt, name="S / Blue").update(is_active=False)  # not sold
        AttributeValue.objects.filter(value="Red").update(value="Crimson")  # renamed shop-wide
        green = attribute_values("Colour", ["Green"])[0]
        AttributeValue.objects.filter(pk=green.pk).update(sort_order=2)
        colour = shirt.product_attributes.get(attribute__name="Colour")
        colour.values.add(green)
        shirt.product_attributes.get(attribute__name="Size").values.remove(AttributeValue.objects.get(value="S"))

        created = VariantService().sync(shirt)

        assert [v.name for v in created] == ["M / Green"]
        active = set(ProductVariant.objects.filter(product=shirt, is_active=True).values_list("name", flat=True))
        assert active == {"M / Crimson", "M / Blue", "M / Green"}  # S no longer offered
        assert VariantService().sync(shirt) == []  # nothing new the second time

    def test_offering_a_value_again_brings_its_variants_back_but_not_those_staff_turned_off(self, shirt):
        ProductVariant.objects.filter(product=shirt, name="S / Blue").update(is_active=False, off_by_staff=True)
        size = shirt.product_attributes.get(attribute__name="Size")
        small = AttributeValue.objects.get(value="S")
        size.values.remove(small)
        VariantService().sync(shirt)  # S / Red turned off by the sync

        size.values.add(small)
        created = VariantService().sync(shirt)

        assert created == []  # the old variants are reused, with their stock
        active = set(ProductVariant.objects.filter(product=shirt, is_active=True).values_list("name", flat=True))
        assert active == {"S / Red", "M / Red", "M / Blue"}

    def test_removing_every_attribute_brings_the_default_variant_back(self, shirt):
        shirt.product_attributes.all().delete()

        VariantService().sync(shirt)

        assert list(ProductVariant.objects.filter(product=shirt, is_active=True).values_list("code", flat=True)) == ["shirt"]


class TestProductPayloads:

    def test_detail_lists_options_variants_with_their_stock_and_tagged_images(self, shirt, product_image_factory):
        set_stock(variant(shirt, "S / Red"), 3)
        set_stock(variant(shirt, "M / Red"), 20)
        AttributeValue.objects.filter(value="Red").update(swatch="#E53935")
        red = AttributeValue.objects.get(value="Red")
        product_image_factory(product=shirt, alt_text="Red front", attribute_value=red, sort_order=0)
        product_image_factory(product=shirt, alt_text="Label", sort_order=1)

        data = detail(shirt)

        assert data["has_variants"] is True
        assert data["options"] == [
            {"name": "Size", "values": ["S", "M"], "swatches": {}},
            {"name": "Colour", "values": ["Red", "Blue"], "swatches": {"Red": "#E53935"}},
        ]
        variants = {v["name"]: v for v in data["variants"]}
        assert variants["S / Red"] == {
            "code": "shirt-s-red", "name": "S / Red", "options": {"Size": "S", "Colour": "Red"},
            "in_stock": True, "stock_left": 3,
        }
        assert (variants["M / Red"]["in_stock"], variants["M / Red"]["stock_left"]) == (True, None)
        assert (variants["S / Blue"]["in_stock"], variants["S / Blue"]["stock_left"]) == (False, None)
        assert (data["in_stock"], data["stock_left"]) == (True, None)  # 23 units over all variants
        assert [(i["alt"], i["option"]) for i in data["images"]] == [
            ("Red front", {"name": "Colour", "value": "Red"}), ("Label", None),
        ]

    def test_a_simple_product_has_one_variant_coded_like_the_product(self, product_factory):
        data = detail(product_factory(code="kettle"))

        assert (data["has_variants"], data["options"]) == (False, [])
        assert data["variants"] == [{"code": "kettle", "name": "", "options": {}, "in_stock": True, "stock_left": None}]

    def test_list_marks_products_with_options_and_counts_stock_over_variants(self, shirt, product_factory):
        product_factory(code="kettle")
        assert {p["code"]: (p["has_variants"], p["in_stock"]) for p in APIClient().get(LIST_URL).data["results"]} == {
            "shirt": (True, False), "kettle": (False, True),
        }

        set_stock(variant(shirt, "M / Blue"), 2)

        listed = {p["code"]: p for p in APIClient().get(LIST_URL).data["results"]}
        assert (listed["shirt"]["in_stock"], listed["shirt"]["stock_left"]) == (True, 2)


    def test_untracked_product_with_no_active_variant_is_out_of_stock(self, product_factory):
        product = product_factory(code="mug", track_stock=False)
        add_options(product, Colour=["White"])
        ProductVariant.objects.filter(product=product).update(is_active=False)

        listed = APIClient().get(LIST_URL).data["results"][0]
        data = detail(product)

        assert (listed["in_stock"], data["in_stock"], data["variants"]) == (False, False, [])


class TestCart:

    def test_each_variant_is_its_own_line(self, shirt):
        set_stock(variant(shirt, "S / Red"), 5)
        set_stock(variant(shirt, "M / Red"), 5)
        client = APIClient()
        token = client.post(ITEMS_URL, {"variant_code": "shirt-s-red", "quantity": 1}).data["cart_token"]
        client.credentials(HTTP_X_CART_TOKEN=str(token))
        client.post(ITEMS_URL, {"variant_code": "shirt-m-red", "quantity": 2})

        items = client.get(CART_URL).data["items"]

        assert [(i["product"]["code"], i["variant"], i["quantity"]) for i in items] == [
            ("shirt", {"code": "shirt-s-red", "name": "S / Red", "options": {"Size": "S", "Colour": "Red"}}, 1),
            ("shirt", {"code": "shirt-m-red", "name": "M / Red", "options": {"Size": "M", "Colour": "Red"}}, 2),
        ]
        line = reverse("api/v1/:carts:cart-item", kwargs={"variant_code": "shirt-m-red"})
        assert client.patch(line, {"quantity": 3}).status_code == status.HTTP_200_OK
        assert client.delete(line).data["items"][0]["variant"]["code"] == "shirt-s-red"

    def test_product_code_needs_a_variant_when_there_are_options(self, shirt, product_factory):
        simple = product_factory(code="kettle")

        with_options = APIClient().post(ITEMS_URL, {"product_code": "shirt", "quantity": 1})
        without = APIClient().post(ITEMS_URL, {"product_code": "kettle", "quantity": 1})
        unknown = APIClient().post(ITEMS_URL, {"variant_code": "shirt-xl-red", "quantity": 1})

        assert (with_options.status_code, with_options.data["error_code"]) == (400, "VARIANT_REQUIRED")
        assert without.data["items"][0]["variant"] == {"code": simple.code, "name": "", "options": {}}
        assert (unknown.status_code, unknown.data["error_code"]) == (404, "VARIANT_NOT_FOUND")
        assert not Cart.objects.filter(items__isnull=True).exists()  # failed adds leave no empty cart

    def test_stock_is_checked_per_variant_and_inactive_variants_are_unavailable(self, shirt, user):
        small = variant(shirt, "S / Red")
        set_stock(small, 1)
        set_stock(variant(shirt, "M / Red"), 9)
        client = client_for(user)

        short = client.post(ITEMS_URL, {"variant_code": small.code, "quantity": 2})
        assert (short.data["error_code"], short.data["errors"]) == ("INSUFFICIENT_STOCK", {
            "product_code": "shirt", "product_name": "Shirt", "variant_code": "shirt-s-red",
            "variant_name": "S / Red", "available": 1,
        })
        client.post(ITEMS_URL, {"variant_code": "shirt-m-red", "quantity": 1})
        ProductVariant.objects.filter(code="shirt-m-red").update(is_active=False)

        assert client.get(CART_URL).data["items"][0]["available"] is False
        refused = client.post(ITEMS_URL, {"variant_code": "shirt-m-red", "quantity": 1})
        assert refused.data["error_code"] == "PRODUCT_NOT_AVAILABLE"


class TestCheckout:

    def test_checkout_takes_and_cancel_returns_each_variants_stock(self, shirt, user):
        Address.objects.create(user=user, recipient_name="N", phone_number="+8801811000000",
                               area=AreaFactory(code="variant-area"), address_line="L")
        for name, stock in (("S / Red", 4), ("M / Blue", 4)):
            set_stock(variant(shirt, name), stock)
        client = client_for(user)
        client.post(ITEMS_URL, {"variant_code": "shirt-s-red", "quantity": 1})
        client.post(ITEMS_URL, {"variant_code": "shirt-m-blue", "quantity": 3})

        response = client.post(ORDERS_URL, {})

        assert response.status_code == status.HTTP_201_CREATED
        assert [(i["product_code"], i["variant_code"], i["variant_name"], i["quantity"]) for i in response.data["items"]] == [
            ("shirt", "shirt-s-red", "S / Red", 1), ("shirt", "shirt-m-blue", "M / Blue", 3),
        ]
        stock = lambda: dict(ProductVariant.objects.filter(product=shirt, stock__gt=0).values_list("name", "stock"))
        assert stock() == {"S / Red": 3, "M / Blue": 1}

        order = Order.objects.get(uuid=response.data["uuid"])
        client.post(reverse("api/v1/:orders:order-cancel", kwargs={"uuid": order.uuid}))
        assert stock() == {"S / Red": 4, "M / Blue": 4}
        assert StockMovement.objects.filter(order=order, product=shirt).count() == 4

    def test_buying_any_variant_lets_the_customer_review_the_product(self, shirt, user, django_user_model):
        Address.objects.create(user=user, recipient_name="N", phone_number="+8801811000000",
                               area=AreaFactory(code="variant-area-2"), address_line="L")
        set_stock(variant(shirt, "M / Red"), 1)
        client_for(user).post(ITEMS_URL, {"variant_code": "shirt-m-red", "quantity": 1})
        order = Order.objects.get(uuid=client_for(user).post(ORDERS_URL, {}).data["uuid"])
        staff = django_user_model.objects.create_superuser("01799999981", "Admin-Pass-42")
        for step in (OrderStatus.CONFIRMED, OrderStatus.SHIPPED, OrderStatus.DELIVERED):
            OrderService().change_status(order, step, staff)

        assert ReviewService().can_review(user, shirt) is True


class TestAdmin:

    @pytest.fixture
    def admin(self, django_user_model):
        client = Client()
        client.force_login(django_user_model.objects.create_superuser("01799999982", "Admin-Pass-42"))
        return client

    @staticmethod
    def save(admin, product, attributes):
        """Save the product page offering ``attributes``: [(attribute, [values])]."""
        url = f"/admin/products/product/{product.pk}/change/"
        form = admin.get(url).context["adminform"].form
        data = {name: form[name].value() for name in form.fields if form[name].value() is not None}
        variants = list(ProductVariant.objects.filter(product=product))
        existing = {pa.attribute_id: pa.pk for pa in product.product_attributes.all()}
        data.update({
            "product_attributes-TOTAL_FORMS": len(attributes), "product_attributes-INITIAL_FORMS": len(existing),
            "variants-TOTAL_FORMS": len(variants), "variants-INITIAL_FORMS": len(variants),
            "images-TOTAL_FORMS": 0, "images-INITIAL_FORMS": 0,
            "specifications-TOTAL_FORMS": 0, "specifications-INITIAL_FORMS": 0,
            "stock_movements-TOTAL_FORMS": 0, "stock_movements-INITIAL_FORMS": 0,
            "stock_movements-2-TOTAL_FORMS": 0, "stock_movements-2-INITIAL_FORMS": 0,
        })
        for i, (attribute, values) in enumerate(attributes):
            if attribute.pk in existing:
                data[f"product_attributes-{i}-id"] = existing[attribute.pk]
            data.update({f"product_attributes-{i}-product": product.pk, f"product_attributes-{i}-attribute": attribute.pk,
                         f"product_attributes-{i}-values": [value.pk for value in values]})
        for i, var in enumerate(variants):
            data.update({f"variants-{i}-id": var.pk, f"variants-{i}-product": product.pk,
                         f"variants-{i}-code": var.code, f"variants-{i}-sort_order": var.sort_order})
            if var.is_active:
                data[f"variants-{i}-is_active"] = "on"
        return admin.post(url, data)

    def test_picking_attribute_values_creates_the_variants_once(self, admin, product_factory):
        product = product_factory(code="tee")
        sizes = attribute_values("Size", ["S", "M", "L", "XL"])
        offered = [(sizes[0].attribute, sizes[:3])]  # not XL

        assert self.save(admin, product, offered).status_code == 302
        assert self.save(admin, product, offered).status_code == 302

        assert list(ProductVariant.objects.filter(product=product, is_active=True).values_list("code", flat=True)) == [
            "tee-s", "tee-m", "tee-l",
        ]

    def test_values_of_another_attribute_and_too_many_combinations_are_refused(self, admin, product_factory):
        product = product_factory(code="tee")
        sizes = attribute_values("Size", [str(n) for n in range(11)])
        colours = attribute_values("Colour", [f"C{n}" for n in range(11)], position=1)

        mixed = self.save(admin, product, [(sizes[0].attribute, sizes[:2] + colours[:1])])
        too_many = self.save(admin, product, [(sizes[0].attribute, sizes), (colours[0].attribute, colours)])

        assert mixed.status_code == too_many.status_code == 200  # the page again, with the error
        assert b"Not values of Size: C0." in mixed.content
        assert b"121 combinations" in too_many.content
        assert not ProductAttribute.objects.exists()

    def test_a_value_in_use_cannot_be_deleted(self, admin, shirt):
        size = Attribute.objects.get(name="Size")
        values = list(size.values.all())
        data = {"name": "Size", "sort_order": 0,
                "values-TOTAL_FORMS": len(values), "values-INITIAL_FORMS": len(values)}
        for i, value in enumerate(values):
            data.update({f"values-{i}-id": value.pk, f"values-{i}-attribute": size.pk,
                         f"values-{i}-value": value.value, f"values-{i}-sort_order": value.sort_order})
        data["values-0-DELETE"] = "on"

        response = admin.post(f"/admin/products/attribute/{size.pk}/change/", data)

        assert response.status_code == 200
        assert b"is used by products" in response.content
        assert size.values.count() == 2
