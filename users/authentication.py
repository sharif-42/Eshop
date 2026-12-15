from rest_framework_simplejwt.authentication import JWTAuthentication as BaseJWTAuthentication
from rest_framework_simplejwt.exceptions import InvalidToken

from users.exceptions import AccountBlockedException


def user_can_authenticate(user) -> bool:
    """Active and not blocked. Also simplejwt's USER_AUTHENTICATION_RULE (checked on refresh)."""
    return user is not None and user.is_active and not user.is_blocked


class JWTAuthentication(BaseJWTAuthentication):
    """
    simplejwt's authentication, plus: a blocked user's tokens stop working immediately, and so do
    access tokens issued before the user's last password reset.
    """

    def get_user(self, validated_token):
        user = super().get_user(validated_token)
        if user.is_blocked:
            raise AccountBlockedException()
        if self._issued_before_password_change(user, validated_token):
            raise InvalidToken("Token was issued before the password was changed.")
        return user

    @staticmethod
    def _issued_before_password_change(user, token) -> bool:
        changed = user.password_changed_at
        issued_at = token.get("iat")
        # iat is whole seconds; tokens from the reset itself are issued in the same second.
        return changed is not None and issued_at is not None and issued_at < int(changed.timestamp())
