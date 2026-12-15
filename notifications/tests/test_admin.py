import pytest
from django.test import Client

from notifications.models import SmsMessage

pytestmark = pytest.mark.django_db


def test_sms_log_is_read_only(django_user_model):
    message = SmsMessage.objects.create(phone_number="+8801711000000", kind="order_placed", text="hi", status="sent")
    admin = Client()
    admin.force_login(django_user_model.objects.create_superuser("01799999996", "Admin-Pass-42"))

    assert admin.get("/admin/notifications/smsmessage/").status_code == 200
    assert admin.get("/admin/notifications/smsmessage/add/").status_code == 403
    page = admin.get(f"/admin/notifications/smsmessage/{message.pk}/change/")
    assert page.status_code == 200 and b'name="text"' not in page.content  # view only
