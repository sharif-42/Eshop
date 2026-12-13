import pytest
from django.test import Client

from users.models import User

pytestmark = pytest.mark.django_db


@pytest.fixture
def staff_client(django_user_model):
    admin = django_user_model.objects.create_superuser("01799999999", "Admin-Pass-42")
    client = Client()
    client.force_login(admin)
    return client


def test_user_search_and_add_form_work(staff_client):
    assert staff_client.get("/admin/users/user/?q=0171").status_code == 200

    response = staff_client.post("/admin/users/user/add/", {
        "phone_number": "01712-345678",
        "email": "New@Example.com",
        "usable_password": "true",
        "password1": "Str0ng-pass-xyz",
        "password2": "Str0ng-pass-xyz",
    })

    assert response.status_code == 302
    created = User.objects.get(phone_number="+8801712345678")
    assert created.email == "new@example.com"
