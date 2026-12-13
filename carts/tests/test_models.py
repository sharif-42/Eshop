import pytest
from django.db import IntegrityError, transaction

pytestmark = pytest.mark.django_db


def test_same_product_twice_in_one_cart_is_rejected(cart, product, cart_item_factory):
    cart_item_factory(cart=cart, product=product)

    with pytest.raises(IntegrityError), transaction.atomic():
        cart_item_factory(cart=cart, product=product)
