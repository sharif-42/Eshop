import re
import time
from datetime import timedelta

import pytest
from django.urls import reverse
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken

from notifications.models import SmsMessage
from users.models import PasswordResetCode

pytestmark = pytest.mark.django_db

REQUEST_URL = reverse("api/v1/:users:password-reset")
CONFIRM_URL = reverse("api/v1/:users:password-reset-confirm")
LOGIN_URL = reverse("api/v1/:users:login")
REFRESH_URL = reverse("api/v1/:users:token-refresh")
ME_URL = reverse("api/v1/:users:me")
PHONE = "01712345678"
NEW_PASSWORD = "Brand-New-Secret-77"


def request_code(phone=PHONE):
    return APIClient().post(REQUEST_URL, {"phone_number": phone})


def confirm(code, password=NEW_PASSWORD, phone=PHONE):
    return APIClient().post(CONFIRM_URL, {"phone_number": phone, "code": code, "new_password": password})


def sent_code(sms_outbox):
    """The code in the last SMS sent."""
    return re.search(r"\b(\d{6})\b", sms_outbox[-1][1]).group(1)


def authed(access):
    client = APIClient()
    client.credentials(HTTP_AUTHORIZATION=f"JWT {access}")
    return client


def test_request_texts_a_six_digit_code_and_logs_it_masked(user, sms_outbox):
    response = request_code("+880 1712-345678")

    assert response.status_code == status.HTTP_200_OK
    assert response.data == {
        "message": "If an account uses this number, we've sent it a code.", "expires_in": 300, "resend_after": 60,
    }
    assert len(sms_outbox) == 1 and sms_outbox[0][0] == "+8801712345678"
    code = sent_code(sms_outbox)
    assert "পাসওয়ার্ড রিসেট কোড" in sms_outbox[0][1]
    logged = SmsMessage.objects.get()
    assert (logged.kind, logged.status) == ("password_reset", "sent")
    assert code not in logged.text and "******" in logged.text
    assert code not in PasswordResetCode.objects.get().code_hash


@pytest.mark.parametrize("case", ["unknown", "blocked", "cooldown", "hourly-limit"])
def test_refused_requests_look_the_same_and_send_nothing(make_user, sms_outbox, case):
    user = make_user(is_blocked=case == "blocked") if case != "unknown" else None
    if case == "cooldown":
        request_code()
    if case == "hourly-limit":  # five codes this hour, none in the last minute
        for _ in range(5):
            PasswordResetCode.objects.create(user=user, code_hash="x", expires_at=timezone.now())
        PasswordResetCode.objects.update(created_at=timezone.now() - timedelta(minutes=10))
    already_sent = len(sms_outbox)

    response = request_code()

    assert response.status_code == status.HTTP_200_OK
    assert response.data["message"] == "If an account uses this number, we've sent it a code."
    assert len(sms_outbox) == already_sent


def test_confirm_sets_the_password_and_logs_out_everywhere(user, password, sms_outbox):
    old = APIClient().post(LOGIN_URL, {"identifier": PHONE, "password": password}).data
    # An access token from a moment ago (iat has one-second resolution).
    stale_access = RefreshToken.for_user(user).access_token
    stale_access["iat"] = int(time.time()) - 5
    request_code()

    response = confirm(sent_code(sms_outbox))

    assert response.status_code == status.HTTP_200_OK
    assert response.data["user"]["phone_number"] == "+8801712345678"
    assert authed(response.data["access"]).get(ME_URL).status_code == status.HTTP_200_OK
    assert APIClient().post(LOGIN_URL, {"identifier": PHONE, "password": NEW_PASSWORD}).status_code == 200
    assert APIClient().post(LOGIN_URL, {"identifier": PHONE, "password": password}).status_code == 401
    refreshed = APIClient().post(REFRESH_URL, {"refresh": old["refresh"]})
    assert (refreshed.status_code, refreshed.data["error_code"]) == (401, "INVALID_TOKEN")
    me = authed(str(stale_access)).get(ME_URL)
    assert (me.status_code, me.data["error_code"]) == (status.HTTP_401_UNAUTHORIZED, "TOKEN_NOT_VALID")


@pytest.mark.parametrize("case", ["wrong-five-times", "expired", "used", "never-requested"])
def test_bad_codes_are_refused_alike(user, sms_outbox, case):
    code = None
    if case != "never-requested":
        request_code()
        code = sent_code(sms_outbox)
    if case == "wrong-five-times":
        wrong = f"{(int(code) + 1) % 10 ** 6:06d}"
        for _ in range(5):
            assert confirm(wrong).data["error_code"] == "INVALID_RESET_CODE"
    if case == "expired":
        PasswordResetCode.objects.update(expires_at=timezone.now() - timedelta(seconds=1))
    if case == "used":
        assert confirm(code).status_code == status.HTTP_200_OK

    response = confirm(code or "123456", password="Another-Secret-99")

    assert (response.status_code, response.data["error_code"]) == (status.HTTP_400_BAD_REQUEST, "INVALID_RESET_CODE")


def test_weak_password_is_refused_without_spending_the_code(user, password, sms_outbox):
    request_code()
    code = sent_code(sms_outbox)

    weak = confirm(code, password="123")

    assert (weak.status_code, weak.data["error_code"]) == (status.HTTP_400_BAD_REQUEST, "INVALID_INPUT")
    assert "new_password" in weak.data["errors"]
    assert confirm(code).status_code == status.HTTP_200_OK


def test_a_new_code_replaces_the_old_one(user, sms_outbox):
    request_code()
    first = sent_code(sms_outbox)
    PasswordResetCode.objects.update(created_at=timezone.now() - timedelta(minutes=2))  # past the cooldown
    request_code()
    second = sent_code(sms_outbox)

    if first != second:  # 1 in a million they match
        assert confirm(first).data["error_code"] == "INVALID_RESET_CODE"
    assert confirm(second).status_code == status.HTTP_200_OK
