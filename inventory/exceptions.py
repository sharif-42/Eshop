from django.utils.translation import gettext_lazy as _

from rest_utils.exceptions import BadRequestException


class InsufficientStockException(BadRequestException):
    default_code = "INSUFFICIENT_STOCK"
    default_detail = _("Not enough stock.")
