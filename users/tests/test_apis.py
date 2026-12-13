import pytest
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APIClient

from users.models import User, UserLoginLog

pytestmark = pytest.mark.django_db

SIGNUP_URL = reverse("api/v1/:users:signup")
LOGIN_URL = reverse("api/v1/:users:login")
REFRESH_URL = reverse("api/v1/:users:token-refresh")
LOGOUT_URL = reverse("api/v1/:users:logout")
ME_URL = reverse("api/v1/:users:me")


def login(identifier, password):
    return APIClient().post(LOGIN_URL, {"identifier": identifier, "password": password})


def authed(access):
    client = APIClient()
    client.credentials(HTTP_AUTHORIZATION=f"JWT {access}")
    return client


class TestSignup:

    def test_signup_normalizes_contact_details_and_logs_in(self, password):
        response = APIClient().post(SIGNUP_URL, {
            "phone_number": "01712-345678", "password": password,
            "email": "New.Shopper@Example.com", "first_name": "Rahim",
        })

        assert response.status_code == status.HTTP_201_CREATED
        assert response.data["user"]["phone_number"] == "+8801712345678"
        assert response.data["user"]["email"] == "new.shopper@example.com"
        assert authed(response.data["access"]).get(ME_URL).status_code == status.HTTP_200_OK

    def test_signup_without_email(self, password):
        response = APIClient().post(SIGNUP_URL, {"phone_number": "01712345678", "password": password})

        assert response.status_code == status.HTTP_201_CREATED
        assert User.objects.get().email is None

    def test_duplicate_phone_or_email(self, user, password):
        phone = APIClient().post(SIGNUP_URL, {"phone_number": "01712-345678", "password": password})
        email = APIClient().post(SIGNUP_URL, {
            "phone_number": "01812345678", "password": password, "email": "SHOPPER@example.com",
        })

        assert (phone.status_code, phone.data["error_code"]) == (400, "PHONE_ALREADY_EXISTS")
        assert (email.status_code, email.data["error_code"]) == (400, "EMAIL_ALREADY_EXISTS")

    def test_weak_password_and_invalid_phone_are_rejected(self, password):
        weak = APIClient().post(SIGNUP_URL, {"phone_number": "01712345678", "password": "12345678"})
        bad_phone = APIClient().post(SIGNUP_URL, {"phone_number": "029123456", "password": password})

        for response in (weak, bad_phone):
            assert response.status_code == status.HTTP_400_BAD_REQUEST
            assert response.data["error_code"] == "INVALID_INPUT"
        assert not User.objects.exists()


class TestLogin:

    @pytest.mark.parametrize("identifier", ["01712345678", "+880 1712-345678", "SHOPPER@example.com"])
    def test_login_by_phone_or_email(self, user, password, identifier):
        response = login(identifier, password)

        assert response.status_code == status.HTTP_200_OK
        assert {"access", "refresh", "user"} <= response.data.keys()
        user.refresh_from_db()
        assert user.last_login is not None
        assert UserLoginLog.objects.get().is_successful is True

    def test_unknown_account_and_wrong_password_look_the_same(self, make_user, password):
        make_user("01712345678", is_active=True)
        make_user("01812345678", is_active=False)

        responses = [
            login("01712345678", "wrong-password"),
            login("01999999999", password),
            login("01812345678", password),  # inactive
        ]

        assert {(r.status_code, r.data["error_code"], r.data["message"]) for r in responses} == {
            (401, "INVALID_CREDENTIALS", "Phone number, email or password is incorrect.")
        }
        assert list(UserLoginLog.objects.values_list("is_successful", flat=True)) == [False, False, False]

    def test_blocked_account_with_correct_password(self, make_user, password):
        make_user("01712345678", is_blocked=True)

        response = login("01712345678", password)

        assert (response.status_code, response.data["error_code"]) == (403, "ACCOUNT_BLOCKED")

    def test_login_is_throttled(self, user):
        for _ in range(5):
            login("01712345678", "wrong-password")

        assert login("01712345678", "wrong-password").status_code == status.HTTP_429_TOO_MANY_REQUESTS


class TestTokens:

    def test_refresh_rotates_and_old_refresh_token_dies(self, user, password):
        tokens = login("01712345678", password).data

        refreshed = APIClient().post(REFRESH_URL, {"refresh": tokens["refresh"]})
        reused = APIClient().post(REFRESH_URL, {"refresh": tokens["refresh"]})

        assert refreshed.status_code == status.HTTP_200_OK
        assert refreshed.data["refresh"] != tokens["refresh"]
        assert (reused.status_code, reused.data["error_code"]) == (401, "INVALID_TOKEN")

    def test_logout_revokes_refresh_token_and_is_repeatable(self, user, password):
        refresh = login("01712345678", password).data["refresh"]

        first = APIClient().post(LOGOUT_URL, {"refresh": refresh})
        second = APIClient().post(LOGOUT_URL, {"refresh": refresh})
        after = APIClient().post(REFRESH_URL, {"refresh": refresh})

        assert first.status_code == second.status_code == status.HTTP_204_NO_CONTENT
        assert (after.status_code, after.data["error_code"]) == (401, "INVALID_TOKEN")

    def test_blocking_stops_existing_tokens(self, user, password):
        tokens = login("01712345678", password).data
        user.is_blocked = True
        user.save()

        me = authed(tokens["access"]).get(ME_URL)
        refresh = APIClient().post(REFRESH_URL, {"refresh": tokens["refresh"]})

        assert (me.status_code, me.data["error_code"]) == (403, "ACCOUNT_BLOCKED")
        assert (refresh.status_code, refresh.data["error_code"]) == (401, "INVALID_TOKEN")


class TestMe:

    def test_me_returns_own_profile_without_internal_id(self, user, password):
        access = login("01712345678", password).data["access"]

        response = authed(access).get(ME_URL)

        assert response.data == {
            "phone_number": "+8801712345678",
            "email": "shopper@example.com",
            "first_name": "",
            "last_name": "",
            "joined_date": response.data["joined_date"],
        }

    def test_anonymous_gets_401(self):
        assert APIClient().get(ME_URL).status_code == status.HTTP_401_UNAUTHORIZED
