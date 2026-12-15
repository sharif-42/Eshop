from decimal import Decimal

import pytest
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APIClient

from products.models import AttributeValue, ProductVariant
from products.tests.test_variants import add_options, attribute_values, set_stock, variant

pytestmark = pytest.mark.django_db

LIST_URL = reverse("api/v1/:products:product-list")
FILTERS_URL = reverse("api/v1/:products:product-filters")


def listed(**params):
    response = APIClient().get(LIST_URL, params)
    assert response.status_code == status.HTTP_200_OK, response.data
    return {item["code"] for item in response.data["results"]}


def filters(**params):
    response = APIClient().get(FILTERS_URL, params)
    assert response.status_code == status.HTTP_200_OK, response.data
    return response.data


def counts(data):
    """``{"size": {"m": (2, True), ...}, ...}`` from a filters response."""
    return {
        option["code"]: {value["code"]: (value["count"], value["selected"]) for value in option["values"]}
        for option in data["options"]
    }


def deactivate(product, *names):
    ProductVariant.objects.filter(product=product, name__in=names).update(is_active=False)


@pytest.fixture
def plain(product_factory):
    return product_factory(code="plain")


def test_options_match_on_one_variant(product_factory, plain):
    """Any listed value of an attribute; every attribute on the same active variant."""
    shirt = product_factory(code="shirt")
    add_options(shirt, Size=["M", "L"], Colour=["Red", "Blue"])
    deactivate(shirt, "M / Red", "L / Blue")  # sold only as M / Blue and L / Red

    assert listed(options="size:m;colour:red") == set()
    assert listed(options="size:m,l;colour:red") == {"shirt"}
    assert listed(options="size:M;SIZE:l;colour:red") == {"shirt"}  # case-insensitive, merged
    assert listed(options="colour:blue") == {"shirt"}
    assert listed() == {"shirt", "plain"}  # products without options drop out only when filtering


def test_in_stock_follows_the_matching_variant(product_factory, plain):
    shirt = product_factory(code="shirt", track_stock=True)
    add_options(shirt, Size=["M"], Colour=["Red", "Blue"])
    set_stock(variant(shirt, "M / Blue"), 3)
    product_factory(code="sold-out", track_stock=True, stock=0)

    assert listed(options="size:m;colour:red", in_stock="true") == set()
    assert listed(options="size:m", in_stock="true") == {"shirt"}
    assert listed(in_stock="true") == {"shirt", "plain"}  # untracked counts as in stock
    assert listed(options="size:m;colour:red") == {"shirt"}  # without the toggle, stock is ignored


def test_bad_and_unknown_options():
    assert listed(options="size:huge") == set()
    assert listed(options="fabric:silk") == set()

    for bad in ("size", "size:", ":m", "size:" + ",".join(f"v{n}" for n in range(21))):
        response = APIClient().get(LIST_URL, {"options": bad})
        assert response.status_code == status.HTTP_400_BAD_REQUEST, bad
        assert response.data["error_code"] == "INVALID_INPUT"


def test_filter_counts_ignore_their_own_picks(product_factory, plain):
    full = product_factory(code="full")
    add_options(full, Size=["M", "L"], Colour=["Red", "Blue"])
    blue_m = product_factory(code="blue-m")
    add_options(blue_m, Size=["M"], Colour=["Blue"])
    attribute_values("Size", ["XL"])  # offered by nobody

    assert counts(filters()) == {
        "size": {"m": (2, False), "l": (1, False)},  # XL has no products, so it isn't listed
        "colour": {"red": (1, False), "blue": (2, False)},
    }
    # Picking M keeps the other sizes' counts and narrows the colours to M variants.
    assert counts(filters(options="size:m")) == {
        "size": {"m": (2, True), "l": (1, False)},
        "colour": {"red": (1, False), "blue": (2, False)},
    }
    assert counts(filters(options="size:l")) == {
        "size": {"m": (2, False), "l": (1, True)},
        "colour": {"red": (1, False), "blue": (1, False)},
    }
    # A picked value with no products stays listed so it can be unpicked; colours have none left.
    assert counts(filters(options="size:xl")) == {"size": {"m": (2, False), "l": (1, False), "xl": (0, True)}}


def test_filter_price_range_ignores_the_price_filter(product_factory):
    product_factory(code="cheap", name="Mug", default_price=Decimal("500"))
    product_factory(code="dear", name="Mug deluxe", default_price=Decimal("1000"))
    product_factory(code="other", name="Kettle", default_price=Decimal("3000"))

    assert filters(search="mug", min_price="600")["price"] == {"min": "500.00000", "max": "1000.00000"}
    assert filters(search="nothing-like-this")["price"] is None


def test_codes_typed_in_capitals_still_match(product_factory):
    shirt = product_factory(code="shirt")
    add_options(shirt, Size=["XL"])
    value = AttributeValue.objects.get(value="XL")
    value.code = "XL"
    value.save()
    value.attribute.code = "Size"
    value.attribute.save()

    assert (value.attribute.code, value.code) == ("size", "xl")
    assert listed(options="Size:XL") == {"shirt"}


def test_codes_are_filled_and_unique():
    red, upper, bangla = attribute_values("Colour", ["Red", "RED", "লাল"])
    assert (red.attribute.code, red.code, upper.code, bangla.code) == ("colour", "red", "red-2", "value")
    assert AttributeValue.objects.create(attribute=red.attribute, value="Navy", code="navy-blue").code == "navy-blue"
