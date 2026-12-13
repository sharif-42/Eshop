import pytest
from django.db import IntegrityError, transaction

pytestmark = pytest.mark.django_db


def test_same_phone_in_another_format_is_rejected(make_user):
    make_user("01712345678")

    with pytest.raises(IntegrityError), transaction.atomic():
        make_user("+880 1712-345678")


def test_email_is_unique_regardless_of_case_but_optional(make_user):
    make_user("01712345678", email="Shopper@Example.com")
    make_user("01812345678")
    make_user("01912345678", email="")  # blank is stored as NULL, so it doesn't collide

    with pytest.raises(IntegrityError), transaction.atomic():
        make_user("01612345678", email="shopper@example.COM")
