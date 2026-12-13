import pytest
from django.core.exceptions import ValidationError

from users.utils import normalize_phone


@pytest.mark.parametrize("value", ["01712345678", "01712-345678", "8801712345678", "+8801712345678", "+880 1712 345678"])
def test_common_formats_normalize_to_international_form(value):
    assert normalize_phone(value) == "+8801712345678"


@pytest.mark.parametrize("value", [
    "0171234567",      # too short
    "017123456789",    # too long
    "01212345678",     # 012 is not a mobile operator prefix
    "029123456",       # Dhaka landline
    "+14155552671",    # foreign number
    "",
])
def test_non_bangladeshi_mobile_numbers_are_rejected(value):
    with pytest.raises(ValidationError):
        normalize_phone(value)
