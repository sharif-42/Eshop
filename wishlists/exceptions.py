from django.utils.translation import gettext_lazy as _

from rest_utils.exceptions import BadRequestException


class WishlistFullException(BadRequestException):
    default_code = "WISHLIST_FULL"
    default_detail = _("Your wishlist is full. Remove a product to save another.")
