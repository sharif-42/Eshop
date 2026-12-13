from rest_framework_simplejwt.authentication import JWTAuthentication as BaseJWTAuthentication

from users.exceptions import AccountBlockedException


def user_can_authenticate(user) -> bool:
    """Active and not blocked. Also simplejwt's USER_AUTHENTICATION_RULE (checked on refresh)."""
    return user is not None and user.is_active and not user.is_blocked


class JWTAuthentication(BaseJWTAuthentication):
    """simplejwt's authentication, plus: a blocked user's tokens stop working immediately."""

    def get_user(self, validated_token):
        user = super().get_user(validated_token)
        if user.is_blocked:
            raise AccountBlockedException()
        return user
