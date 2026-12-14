from django.db import models
from django.utils.translation import gettext_lazy as _


class AreaKind(models.TextChoices):
    UPAZILA = "upazila", _("Upazila")
    THANA = "thana", _("Metropolitan thana")
