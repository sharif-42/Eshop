from django.db import models
from django.utils.translation import gettext_lazy as _

from common.models.base import BaseModel
from locations.constants import AreaKind


class Division(BaseModel):
    """One of Bangladesh's divisions."""

    name = models.CharField(max_length=64)
    bn_name = models.CharField(max_length=64, help_text=_("Name in Bengali."))

    class Meta:
        ordering = ["name"]
        constraints = [models.UniqueConstraint(fields=["code"], name="division_unique_code")]

    def __str__(self):
        return self.name


class District(BaseModel):
    division = models.ForeignKey(Division, on_delete=models.PROTECT, related_name="districts")
    name = models.CharField(max_length=64)
    bn_name = models.CharField(max_length=64, help_text=_("Name in Bengali."))

    class Meta:
        ordering = ["name"]
        constraints = [models.UniqueConstraint(fields=["code"], name="district_unique_code")]

    def __str__(self):
        return self.name


class Area(BaseModel):
    """An upazila, or a metropolitan thana of a city the upazilas don't cover."""

    district = models.ForeignKey(District, on_delete=models.PROTECT, related_name="areas")
    name = models.CharField(max_length=64)
    bn_name = models.CharField(max_length=64, help_text=_("Name in Bengali."))
    kind = models.CharField(max_length=16, choices=AreaKind.choices, default=AreaKind.UPAZILA)

    class Meta:
        ordering = ["name"]
        constraints = [models.UniqueConstraint(fields=["code"], name="area_unique_code")]

    def __str__(self):
        return f"{self.name}, {self.district.name}"
