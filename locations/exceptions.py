from django.utils.translation import gettext_lazy as _

from rest_utils.exceptions import NotFoundException


class DivisionNotFoundException(NotFoundException):
    default_code = "DIVISION_NOT_FOUND"
    default_detail = _("Division not found.")


class DistrictNotFoundException(NotFoundException):
    default_code = "DISTRICT_NOT_FOUND"
    default_detail = _("District not found.")


class AreaNotFoundException(NotFoundException):
    default_code = "AREA_NOT_FOUND"
    default_detail = _("Area not found.")
