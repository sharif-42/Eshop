import pytest
from django.test import Client
from django.urls import reverse

from users.models import User, UserLoginLog
from users.models.user_login_log import LoginSource

pytestmark = pytest.mark.django_db

LOGIN_URL = reverse("dashboard:login")
PRODUCTS_URL = reverse("dashboard:product-list")


def log_in(client, phone, password, next_url=""):
    return client.post(LOGIN_URL, {"identifier": phone, "password": password, "next": next_url})


class TestLogin:
    def test_staff_logs_in_and_the_attempt_is_logged_as_a_dashboard_login(self, staff, password):
        client = Client()
        response = log_in(client, "01711111111", password)

        assert response.status_code == 302
        assert client.get(PRODUCTS_URL).status_code == 200
        log = UserLoginLog.objects.get()
        assert (log.user, log.source, log.is_successful) == (staff, LoginSource.DASHBOARD, True)

    @pytest.mark.parametrize("flags, message", [
        ({}, "This account can&#x27;t use the dashboard."),
        ({"is_staff": True, "is_blocked": True}, "This account has been blocked."),
    ])
    def test_non_staff_and_blocked_accounts_are_refused_after_the_right_password(
            self, make_user, password, flags, message):
        make_user(**flags)
        client = Client()
        response = log_in(client, "01711111111", password)

        assert response.status_code == 200
        assert message in response.content.decode()
        assert client.get(PRODUCTS_URL).status_code == 302
        assert not UserLoginLog.objects.get().is_successful

    def test_a_wrong_password_shows_the_generic_message(self, staff):
        response = log_in(Client(), "01711111111", "wrong")
        assert "Phone number, email or password is incorrect." in response.content.decode()

    def test_the_sixth_try_in_a_minute_is_refused_even_with_the_right_password(self, staff, password):
        client = Client()
        for _ in range(5):
            log_in(client, "01711111111", "wrong")

        response = log_in(client, "01711111111", password)

        assert "Too many tries" in response.content.decode()
        assert client.get(PRODUCTS_URL).status_code == 302

    @pytest.mark.parametrize("next_url, expected", [
        ("/dashboard/attributes/", "/dashboard/attributes/"),
        ("https://other.example/dashboard/", "/dashboard/"),
        ("/admin/", "/dashboard/"),
    ])
    def test_next_is_followed_only_to_dashboard_pages_on_this_site(self, staff, password, next_url, expected):
        response = log_in(Client(), "01711111111", password, next_url)
        assert response["Location"] == expected


class TestAccess:
    def test_an_anonymous_visitor_is_sent_to_login_with_next(self):
        response = Client().get(PRODUCTS_URL)
        assert response["Location"] == f"{LOGIN_URL}?next=%2Fdashboard%2Fproducts%2F"

    def test_an_htmx_request_without_a_session_gets_a_full_page_redirect(self, htmx):
        response = Client().get(PRODUCTS_URL, **htmx)
        assert response.status_code == 200
        assert response["HX-Redirect"] == LOGIN_URL

    def test_a_staff_user_blocked_mid_session_is_logged_out_on_the_next_request(self, staff, staff_client):
        User.objects.filter(pk=staff.pk).update(is_blocked=True)

        assert staff_client.get(PRODUCTS_URL)["Location"] == LOGIN_URL
        User.objects.filter(pk=staff.pk).update(is_blocked=False)
        assert staff_client.get(PRODUCTS_URL).status_code == 302  # the session is gone

    def test_logout_needs_a_post(self, staff_client):
        assert staff_client.get(reverse("dashboard:logout")).status_code == 405
        staff_client.post(reverse("dashboard:logout"))
        assert staff_client.get(PRODUCTS_URL).status_code == 302
