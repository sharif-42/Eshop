from django.utils.translation import gettext_lazy as _
from rest_framework import status
from rest_framework.exceptions import APIException

from rest_utils import exceptions as base


class InvalidCredentialsException(base.BaseException):
    """Same message for an unknown identifier and a wrong password, so logins can't probe accounts."""
    status_code = status.HTTP_401_UNAUTHORIZED
    default_code = "INVALID_CREDENTIALS"
    default_detail = _("Phone number, email or password is incorrect.")


class AccountBlockedException(APIException):
    """
    An ``APIException`` (not the internal ``BaseException``) because it is also raised from
    the JWT authentication class: DRF treats ``APIException`` raised there as an
    authentication failure and marks the request anonymous before the error is rendered.
    """
    status_code = status.HTTP_403_FORBIDDEN
    default_code = "ACCOUNT_BLOCKED"
    default_detail = _("This account has been blocked.")


class NotStaffException(base.BaseException):
    """Right password, but the account isn't staff: raised only by the dashboard login."""
    status_code = status.HTTP_403_FORBIDDEN
    default_code = "NOT_STAFF"
    default_detail = _("This account can't use the dashboard.")


class PhoneAlreadyExistsException(base.BadRequestException):
    default_code = "PHONE_ALREADY_EXISTS"
    default_detail = _("An account with this phone number already exists.")


class EmailAlreadyExistsException(base.BadRequestException):
    default_code = "EMAIL_ALREADY_EXISTS"
    default_detail = _("An account with this email already exists.")


class InvalidTokenException(base.BaseException):
    status_code = status.HTTP_401_UNAUTHORIZED
    default_code = "INVALID_TOKEN"
    default_detail = _("Token is invalid or expired.")


class AddressNotFoundException(base.NotFoundException):
    default_code = "ADDRESS_NOT_FOUND"
    default_detail = _("No saved address.")


class InvalidResetCodeException(base.BadRequestException):
    default_code = "INVALID_RESET_CODE"
    default_detail = _("The code is wrong or has expired. Request a new one.")


class CannotBlockStaffException(base.BadRequestException):
    default_code = "CANNOT_BLOCK_STAFF"
    default_detail = _("Staff accounts are blocked in the Django admin, not here.")


class StaffChangeNotAllowedException(base.BadRequestException):
    default_code = "STAFF_CHANGE_NOT_ALLOWED"
    default_detail = _("This account's staff access can't be changed here.")
