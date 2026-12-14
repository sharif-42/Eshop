from django.utils.translation import gettext_lazy as _

from rest_utils.exceptions import BadRequestException, NotFoundException


class OrderNotFoundException(NotFoundException):
    default_code = "ORDER_NOT_FOUND"
    default_detail = _("Order not found.")


class OrderNotCancellableException(BadRequestException):
    default_code = "ORDER_NOT_CANCELLABLE"
    default_detail = _("Only pending orders can be cancelled.")


class InvalidStatusChangeException(BadRequestException):
    default_code = "INVALID_STATUS_CHANGE"
    default_detail = _("The order can't move to that status.")


class CartEmptyException(BadRequestException):
    default_code = "CART_EMPTY"
    default_detail = _("The cart is empty.")


class ProductsNotAvailableException(BadRequestException):
    default_code = "PRODUCTS_NOT_AVAILABLE"
    default_detail = _("Some products in the cart are not available.")


class AddressRequiredException(BadRequestException):
    default_code = "ADDRESS_REQUIRED"
    default_detail = _("Give a delivery address or save a default address first.")


class DeliveryOptionNotAvailableException(BadRequestException):
    default_code = "DELIVERY_OPTION_NOT_AVAILABLE"
    default_detail = _("That delivery option isn't available for this address.")
