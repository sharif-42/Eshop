from django.utils.translation import gettext_lazy as _

from rest_utils.exceptions import BadRequestException


class ReviewNotAllowedException(BadRequestException):
    default_code = "REVIEW_NOT_ALLOWED"
    default_detail = _("You can review this product once an order with it has been delivered.")
