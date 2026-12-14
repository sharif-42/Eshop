from django.conf import settings
from django.core.validators import RegexValidator
from django.db import models
from django.utils.translation import gettext_lazy as _

from users.utils import validate_bd_mobile

validate_postcode = RegexValidator(r"^\d{4}$", _("Enter a 4-digit postcode."), code="invalid_postcode")


class Address(models.Model):
    """A user's saved (default) delivery address. One per user at most."""

    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="address")
    recipient_name = models.CharField(max_length=255)
    phone_number = models.CharField(
        max_length=14, validators=[validate_bd_mobile], help_text=_("Recipient's mobile, stored as +8801XXXXXXXXX."),
    )
    # The area fixes the district and division.
    area = models.ForeignKey("locations.Area", on_delete=models.PROTECT, related_name="+")
    address_line = models.CharField(max_length=512, help_text=_("House, road, block, village..."))
    postcode = models.CharField(max_length=4, blank=True, default="", validators=[validate_postcode])
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name_plural = "addresses"

    def __str__(self):
        return f"{self.recipient_name}, {self.area}"
