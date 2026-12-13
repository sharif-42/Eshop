from django.core.exceptions import ValidationError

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
