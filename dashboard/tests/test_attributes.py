import pytest
from django.urls import reverse

from products.models import AttributeValue
from products.tests.factories import ProductFactory
from products.tests.test_variants import add_options

pytestmark = pytest.mark.django_db


def test_a_value_a_product_uses_can_not_be_removed(staff_client):
    add_options(ProductFactory(name="Polo"), Size=["S", "M"])
    small = AttributeValue.objects.get(value="S")
    values = list(AttributeValue.objects.order_by("sort_order"))
    data = {"name": "Size", "code": "size", "sort_order": "0",
            "values-TOTAL_FORMS": "2", "values-INITIAL_FORMS": "2", "values-MIN_NUM_FORMS": "0",
            "values-MAX_NUM_FORMS": "1000"}
    for index, value in enumerate(values):
        data.update({f"values-{index}-id": value.pk, f"values-{index}-value": value.value,
                     f"values-{index}-code": value.code, f"values-{index}-sort_order": value.sort_order})
    data["values-0-DELETE"] = "on"

    response = staff_client.post(reverse("dashboard:attribute-edit", kwargs={"code": "size"}), data)

    assert "is used by Polo" in response.content.decode()
    assert AttributeValue.objects.filter(pk=small.pk).exists()


def test_added_rows_save_by_value_and_rows_left_without_one_are_skipped(staff_client):
    # The page fills a position into every row it adds, so a row left without a value isn't blank to Django.
    data = {"name": "Size", "code": "", "sort_order": "0",
            "values-TOTAL_FORMS": "3", "values-INITIAL_FORMS": "0", "values-MIN_NUM_FORMS": "0",
            "values-MAX_NUM_FORMS": "1000",
            "values-0-value": "S", "values-0-sort_order": "0",
            "values-1-value": "", "values-1-sort_order": "1",
            "values-2-value": "M", "values-2-sort_order": "2", "values-2-swatch": "#112233"}

    response = staff_client.post(reverse("dashboard:attribute-new"), data)

    assert response.status_code == 302
    assert list(AttributeValue.objects.values_list("value", "code", "swatch")) == [("S", "s", ""), ("M", "m", "#112233")]


def test_an_option_page_lists_the_products_using_it_with_the_values_each_sells(staff_client):
    add_options(ProductFactory(name="Polo", code="polo"), Size=["S", "M"])
    ProductFactory(name="Mug")

    content = staff_client.get(reverse("dashboard:attribute-edit", kwargs={"code": "size"})).content.decode()

    assert reverse("dashboard:product-options", kwargs={"code": "polo"}) in content
    assert "sells S, M" in content and "Mug" not in content
