from datetime import timedelta
from decimal import Decimal

import pytest
from django.urls import reverse
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APIClient

from products.models import Product

pytestmark = pytest.mark.django_db

PRODUCT_LIST_URL = reverse("api/v1/:products:product-list")


def codes(params=None):
    response = APIClient().get(PRODUCT_LIST_URL, params or {})
    assert response.status_code == status.HTTP_200_OK, response.data
    return [item["code"] for item in response.data["results"]]


def make(product_factory, code, *, days_old=0, **fields):
    product = product_factory.create(code=code, **fields)
    # created_at is auto_now_add, so age it afterwards for the "newest" order.
    Product.objects.filter(pk=product.pk).update(created_at=timezone.now() - timedelta(days=days_old))
    return product


def test_search_matches_name_description_and_code_with_name_matches_first(product_factory):
    make(product_factory, "kettle", name="Electric kettle", short_description="Boils water")
    make(product_factory, "panjabi-red", name="Red cotton panjabi", short_description="Eid wear", days_old=1)
    make(product_factory, "panjabi-blue", name="Panjabi, blue", short_description="Eid wear", days_old=2)
    make(product_factory, "saree", name="Jamdani saree", short_description="Goes well with a PANJABI", days_old=3)
    make(product_factory, "gift-panjabi-box", name="Gift box", short_description="Wrapping")

    # Name starts with the term, then name contains it, then description or code only (newest first there).
    assert codes({"search": " panj "}) == ["panjabi-blue", "panjabi-red", "gift-panjabi-box", "saree"]
    assert codes({"search": "", "ordering": "name"}) == [
        "kettle", "gift-panjabi-box", "saree", "panjabi-blue", "panjabi-red",
    ]


def test_price_filter_sort_and_field_use_a_running_sale_price(product_factory, price_factory):
    make(product_factory, "cheap", default_price=Decimal("300"))
    on_sale = make(product_factory, "on-sale", default_price=Decimal("5000"))
    price_factory.create(product=on_sale, amount=Decimal("900"))
    make(product_factory, "dear", default_price=Decimal("2000"))
    # An inactive sale doesn't count.
    price_factory.create(product=make(product_factory, "mid", default_price=Decimal("1200")), amount=1, is_active=False)

    response = APIClient().get(PRODUCT_LIST_URL, {"min_price": "500", "max_price": "1500", "ordering": "-price"})

    assert [(i["code"], i["price"]) for i in response.data["results"]] == [("mid", "1200.00000"), ("on-sale", "900.00000")]
    assert codes({"ordering": "price"}) == ["cheap", "on-sale", "mid", "dear"]


def test_catalog_filter_takes_several_codes_and_lists_each_product_once(
    product_factory, catalog_factory, catalog_product_factory
):
    eid, summer, hidden = (
        catalog_factory.create(code="eid"), catalog_factory.create(code="summer"),
        catalog_factory.create(code="hidden", is_active=False),
    )
    both, only_eid, in_hidden = (
        make(product_factory, "both"), make(product_factory, "only-eid", days_old=1), make(product_factory, "in-hidden"),
    )
    make(product_factory, "none")
    for catalog, product in ((eid, both), (summer, both), (eid, only_eid), (hidden, in_hidden)):
        catalog_product_factory.create(catalog=catalog, product=product)

    assert codes({"catalog": "eid, summer"}) == ["both", "only-eid"]
    assert codes({"catalog": "hidden,nowhere"}) == []


def test_default_order_is_newest_first(product_factory):
    make(product_factory, "old", days_old=5)
    make(product_factory, "new")
    make(product_factory, "middle", days_old=2)

    assert codes() == ["new", "middle", "old"]


@pytest.mark.parametrize("params, field", [
    ({"min_price": "cheap"}, "min_price"),
    ({"max_price": "-1"}, "max_price"),
    ({"min_price": "900", "max_price": "100"}, "min_price"),
    ({"ordering": "popular"}, "ordering"),
    ({"search": "x" * 101}, "search"),
])
def test_invalid_params_are_refused(params, field):
    response = APIClient().get(PRODUCT_LIST_URL, params)

    assert (response.status_code, response.data["error_code"]) == (status.HTTP_400_BAD_REQUEST, "INVALID_INPUT")
    assert field in str(response.data["errors"])
