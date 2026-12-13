import re

from django.core.exceptions import ValidationError
from django.utils.translation import gettext_lazy as _

# Bangladeshi mobile numbers in international form: +880 1[3-9] XXXXXXXX.
BD_MOBILE_RE = re.compile(r"^\+8801[3-9]\d{8}$")
_SEPARATORS_RE = re.compile(r"[\s\-().]")
INVALID_PHONE_MESSAGE = _("Enter a valid Bangladeshi mobile number.")


def normalize_phone(value) -> str:
    """
    Return ``value`` as ``+8801XXXXXXXXX``.

    Accepts the common ways people type a Bangladeshi mobile number
    (``01712-345678``, ``8801712345678``, ``+880 1712 345678``); anything else raises
    ``ValidationError``.
    """
    phone = _SEPARATORS_RE.sub("", str(value or ""))
    if phone.startswith("01"):
        phone = "+88" + phone
    elif phone.startswith("8801"):
        phone = "+" + phone
    validate_bd_mobile(phone)
    return phone


def validate_bd_mobile(value):
    """Model field validator for the stored form."""
    if not BD_MOBILE_RE.match(str(value or "")):
        raise ValidationError(INVALID_PHONE_MESSAGE, code="invalid_phone")
