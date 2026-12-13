from django.utils.translation import gettext_lazy as _

from rest_utils.exceptions import BadRequestException, NotFoundException


class CartNotFoundException(NotFoundException):
    default_code = "CART_NOT_FOUND"
    default_detail = _("Cart not found.")


class CartItemNotFoundException(NotFoundException):
    default_code = "CART_ITEM_NOT_FOUND"
    default_detail = _("Product is not in the cart.")


class ProductNotAvailableException(BadRequestException):
    default_code = "PRODUCT_NOT_AVAILABLE"
    default_detail = _("Product is not available.")
