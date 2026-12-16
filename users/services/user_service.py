from django.core.exceptions import ValidationError

from users.exceptions import CannotBlockStaffException
from users.models import User
from users.utils import normalize_phone


class UserService:
    model = User

    @staticmethod
    def normalize_identifier(identifier) -> str | None:
        """Lowercased email (contains ``@``) or normalized phone; ``None`` if it's neither."""
        identifier = str(identifier or "").strip()
        if "@" in identifier:
            return identifier.lower()
        try:
            return normalize_phone(identifier)
        except ValidationError:
            return None

    def get_by_identifier(self, identifier) -> User | None:
        """The user with this phone number or email, or ``None``."""
        normalized = self.normalize_identifier(identifier)
        if normalized is None:
            return None
        if "@" in normalized:
            return self.model.objects.filter(email__iexact=normalized).first()
        return self.model.objects.filter(phone_number=normalized).first()

    @staticmethod
    def set_blocked(user, blocked) -> bool:
        """
        Block or unblock a customer; True when it changed. A blocked account can't log in, refresh
        or use its tokens (see AuthService and users.authentication). Staff accounts are refused.
        """
        if user.is_staff:
            raise CannotBlockStaffException()
        if user.is_blocked == blocked:
            return False
        user.is_blocked = blocked
        user.save(update_fields=["is_blocked", "updated_at"])
        return True
