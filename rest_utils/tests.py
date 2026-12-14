import pytest
from django.urls import reverse
from rest_framework.test import APIClient


@pytest.mark.django_db
def test_wrong_method_names_the_method():
    response = APIClient().put(reverse("api/v1/:catalogs:catalog-list"))

    assert response.status_code == 405
    assert response.json() == {"message": 'Method "PUT" not allowed.', "error_code": "NOT_ALLOWED", "errors": []}
