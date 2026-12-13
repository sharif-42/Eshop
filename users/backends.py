from django.contrib.auth.backends import ModelBackend

from users.authentication import user_can_authenticate
from users.models import User
from users.services import UserService


class PhoneOrEmailBackend(ModelBackend):
    """
    Password login by phone number (any common format) or email (any case).
    Used by the Django admin login, which passes the identifier as ``username``.
    """

    def authenticate(self, request, username=None, password=None, identifier=None, **kwargs):
        identifier = identifier or username or kwargs.get(User.USERNAME_FIELD)
        if not identifier or password is None:
            return None
        user = UserService().get_by_identifier(identifier)
        if user is None:
            # Hash anyway so unknown accounts take as long as wrong passwords.
            User().set_password(password)
            return None
        if user.check_password(password) and self.user_can_authenticate(user):
            return user
        return None

    def user_can_authenticate(self, user):
        return user_can_authenticate(user)
