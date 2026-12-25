import pytest
from django.test import Client
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APIClient

from inventory.models import StockMovement
from orders.constants import OrderStatus
from orders.models import Order
from products.models import ProductVariant
from products.tests.factories import default_variant

pytestmark = pytest.mark.django_db

ORDERS_URL = reverse("api/v1/:orders:order-list")
ITEMS_URL = reverse("api/v1/:carts:cart-items")
CART_URL = reverse("api/v1/:carts:cart-details")


def client_for(user):
    client = APIClient()
    client.force_authenticate(user)
    return client


def detail(product):
    return APIClient().get(reverse("api/v1/:products:product-details", kwargs={"code": product.code})).data


def set_stock(product, stock):
    ProductVariant.objects.filter(product=product, is_default=True).update(stock=stock)


def stock_of(product):
    return default_variant(product).stock


def movements(product):
    return list(StockMovement.objects.filter(product=product).order_by("id").values_list("reason", "change", "stock_after"))


class TestShopperFields:

    @pytest.mark.parametrize("kwargs, in_stock, stock_left", [
        ({"track_stock": False, "stock": 0}, True, None),              # untracked: unlimited
        ({"track_stock": True, "stock": 0, "pre_order": True}, True, None),  # pre-order: can be owed
        ({"track_stock": True, "stock": 0}, False, None),
        ({"track_stock": True, "stock": 3}, True, 3),                  # low: shown
        ({"track_stock": True, "stock": 5}, True, 5),                  # at the threshold: shown
        ({"track_stock": True, "stock": 6}, True, None),               # above it: hidden
    ])
    def test_in_stock_and_stock_left(self, product_factory, kwargs, in_stock, stock_left):
        data = detail(product_factory(**kwargs))

        assert (data["in_stock"], data["stock_left"]) == (in_stock, stock_left)

    def test_detail_reads_stock_fresh_despite_the_product_cache(self, tracked):
        product = tracked(1)
        assert detail(product)["in_stock"] is True  # caches the product

        set_stock(product, 0)

        assert detail(product)["in_stock"] is False


class TestCart:

    def test_add_and_update_above_stock_are_refused_with_the_available_count(self, user, tracked):
        product = tracked(3)
        client = client_for(user)
        assert client.post(ITEMS_URL, {"product_code": product.code, "quantity": 2}).status_code == 201

        add = client.post(ITEMS_URL, {"product_code": product.code, "quantity": 2})  # 2 + 2 > 3
        update = client.patch(reverse("api/v1/:carts:cart-item", kwargs={"variant_code": product.code}), {"quantity": 4})

        for response in (add, update):
            assert response.status_code == status.HTTP_400_BAD_REQUEST
            assert (response.data["error_code"], response.data["errors"]) == (
                "INSUFFICIENT_STOCK", {"product_code": product.code, "product_name": product.name,
                                       "variant_code": product.code, "variant_name": "", "available": 3},
            )
        assert client.get(CART_URL).data["items"][0]["quantity"] == 2

    def test_item_is_flagged_when_stock_falls_below_its_quantity(self, user, tracked, cart_factory, cart_item_factory):
        cart = cart_factory(user=user)
        low = cart_item_factory(cart=cart, product=tracked(1), quantity=3).product
        gone = cart_item_factory(cart=cart, product=tracked(0), quantity=1).product

        items = {item["product"]["code"]: item for item in client_for(user).get(CART_URL).data["items"]}

        assert (items[low.code]["available"], items[low.code]["available_quantity"]) == (True, 1)
        assert (items[gone.code]["available"], items[gone.code]["available_quantity"]) == (False, 0)


class TestCheckoutAndCancel:

    @pytest.fixture
    def cart(self, user, saved_address, cart_factory):
        return cart_factory(user=user)

    def test_checkout_takes_stock_and_cancel_returns_it_once(self, user, cart, tracked, product_factory, cart_item_factory):
        normal = tracked(5)
        owed = tracked(0, pre_order=True)
        untracked = product_factory()
        for product in (normal, owed, untracked):
            cart_item_factory(cart=cart, product=product, quantity=2)

        response = client_for(user).post(ORDERS_URL, {})
        assert response.status_code == status.HTTP_201_CREATED
        assert movements(normal) == [("sale", -2, 3)]
        assert movements(owed) == [("sale", -2, -2)]
        assert movements(untracked) == []

        cancel = reverse("api/v1/:orders:order-cancel", kwargs={"uuid": response.data["uuid"]})
        assert client_for(user).post(cancel).status_code == status.HTTP_200_OK
        client_for(user).post(cancel)  # already cancelled: refused, returns nothing more

        assert movements(normal) == [("sale", -2, 3), ("cancellation", 2, 5)]
        assert movements(owed) == [("sale", -2, -2), ("cancellation", 2, 0)]

    def test_short_stock_fails_checkout_and_changes_nothing(self, user, cart, tracked, cart_item_factory):
        enough, short = tracked(5), tracked(5)
        cart_item_factory(cart=cart, product=enough, quantity=1)
        cart_item_factory(cart=cart, product=short, quantity=2)
        set_stock(short, 1)  # sold elsewhere after it was added to the cart

        response = client_for(user).post(ORDERS_URL, {})

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert response.data["error_code"] == "INSUFFICIENT_STOCK"
        assert response.data["errors"] == [{"product_code": short.code, "product_name": short.name,
                                            "variant_code": short.code, "variant_name": "", "available": 1}]
        assert not Order.objects.exists() and not StockMovement.objects.exists()
        assert cart.items.count() == 2

    def test_staff_cancelling_in_the_admin_returns_stock(self, user, cart, tracked, cart_item_factory, django_user_model):
        product = tracked(4)
        cart_item_factory(cart=cart, product=product, quantity=3)
        order = Order.objects.get(uuid=client_for(user).post(ORDERS_URL, {}).data["uuid"])
        admin = Client()
        admin.force_login(django_user_model.objects.create_superuser("01799999996", "Admin-Pass-42"))

        response = admin.post("/admin/orders/order/", {"action": "cancel_orders", "_selected_action": [order.pk]})

        assert response.status_code == 302
        order.refresh_from_db()
        assert order.status == OrderStatus.CANCELLED
        assert movements(product) == [("sale", -3, 1), ("cancellation", 3, 4)]


class TestAdminStockChange:

    @pytest.fixture
    def admin(self, django_user_model):
        client = Client()
        client.force_login(django_user_model.objects.create_superuser("01799999995", "Admin-Pass-42"))
        return client

    @staticmethod
    def post(admin, product, change, reason="restock", note=""):
        url = f"/admin/products/product/{product.pk}/change/"
        variant = default_variant(product)
        form = admin.get(url).context["adminform"].form
        data = {name: form[name].value() for name in form.fields if form[name].value() is not None}
        data.update({
            "product_attributes-TOTAL_FORMS": 0, "product_attributes-INITIAL_FORMS": 0,
            "variants-TOTAL_FORMS": 1, "variants-INITIAL_FORMS": 1,
            "variants-0-id": variant.pk, "variants-0-product": product.pk, "variants-0-code": variant.code,
            "variants-0-is_active": "on", "variants-0-sort_order": 0,
            "images-TOTAL_FORMS": 0, "images-INITIAL_FORMS": 0,
            "specifications-TOTAL_FORMS": 0, "specifications-INITIAL_FORMS": 0,
            "stock_movements-TOTAL_FORMS": 1, "stock_movements-INITIAL_FORMS": 0,
            "stock_movements-0-variant": variant.pk,  # preselected: the only variant
            "stock_movements-0-change": change, "stock_movements-0-reason": reason, "stock_movements-0-note": note,
            "stock_movements-2-TOTAL_FORMS": 0, "stock_movements-2-INITIAL_FORMS": 0,
        })
        return admin.post(url, data)

    def test_restock_and_adjustment_are_logged_with_the_staff_user(self, admin, tracked):
        product = tracked(2)

        assert self.post(admin, product, 10, note="Delivery from supplier").status_code == 302
        assert self.post(admin, product, -3, reason="adjustment", note="Damaged").status_code == 302

        assert stock_of(product) == 9
        assert movements(product) == [("restock", 10, 12), ("adjustment", -3, 9)]
        assert StockMovement.objects.filter(product=product, created_by__isnull=True).count() == 0

    def test_stock_cannot_be_adjusted_below_zero(self, admin, tracked):
        product = tracked(2)

        response = self.post(admin, product, -3, reason="adjustment")

        assert response.status_code == 200  # form shown again with the error
        assert stock_of(product) == 2 and not StockMovement.objects.exists()

    def test_saving_the_product_with_the_stock_row_left_blank_changes_no_stock(self, admin, tracked):
        product = tracked(2)

        assert self.post(admin, product, "").status_code == 302

        assert stock_of(product) == 2 and not StockMovement.objects.exists()
