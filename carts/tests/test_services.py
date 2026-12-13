import pytest

from carts.exceptions import CartNotFoundException
from carts.models import Cart
from carts.services import CartService

pytestmark = pytest.mark.django_db


def test_merge_moves_guest_items_and_keeps_larger_quantity(user, cart_factory, cart_item_factory, product_factory):
    shared, guest_only, user_only = product_factory.create_batch(3)
    user_cart = cart_factory(user=user)
    guest_cart = cart_factory()
    cart_item_factory(cart=user_cart, product=shared, quantity=2)
    cart_item_factory(cart=user_cart, product=user_only, quantity=1)
    cart_item_factory(cart=guest_cart, product=shared, quantity=5)
    cart_item_factory(cart=guest_cart, product=guest_only, quantity=3)

    CartService().merge(guest_cart, user_cart)

    quantities = dict(user_cart.items.values_list("product_id", "quantity"))
    assert quantities == {shared.id: 5, guest_only.id: 3, user_only.id: 1}
    assert not Cart.objects.filter(pk=guest_cart.pk).exists()


def test_expired_guest_cart_is_not_found(cart, expire):
    expire(cart)

    with pytest.raises(CartNotFoundException):
        CartService().get_cart(user=None, token=str(cart.token))


def test_delete_expired_guest_carts_removes_only_expired_guest_carts(user, cart_factory, expire):
    expired_guest = cart_factory()
    fresh_guest = cart_factory()
    old_user_cart = cart_factory(user=user)
    expire(expired_guest)
    expire(old_user_cart)

    deleted = CartService().delete_expired_guest_carts()

    assert deleted == 1
    assert set(Cart.objects.values_list("pk", flat=True)) == {fresh_guest.pk, old_user_cart.pk}
