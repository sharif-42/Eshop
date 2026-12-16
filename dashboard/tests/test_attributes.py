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
