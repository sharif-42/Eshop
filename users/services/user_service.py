from django.core.exceptions import ValidationError

from users.exceptions import CannotBlockStaffException, StaffChangeNotAllowedException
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

    @staticmethod
    def set_staff(user, staff, by) -> bool:
        """
        Give ``user`` dashboard access or take it away; True when it changed. Only superusers (``by``) may;
        you can't take away your own, a superuser's stays (Django admin), and a blocked or deactivated
        account can't get it. Their open dashboard session ends at its next request (StaffRequiredMixin).
        """
        error = UserService.staff_change_error(user, staff, by)
        if error:
            raise StaffChangeNotAllowedException(message=error)
        if user.is_staff == staff:
            return False
        user.is_staff = staff
        user.save(update_fields=["is_staff", "updated_at"])
        return True

    @staticmethod
    def staff_change_error(user, staff, by) -> str | None:
        if not by.is_superuser:
            return "Only superusers can change staff access."
        if not staff and user.pk == by.pk:
            return "You can't take away your own access."
        if not staff and user.is_superuser:
            return "Superusers keep their access. Change them in the Django admin."
        if staff and (user.is_blocked or not user.is_active):
            return "This account is blocked or deactivated. Unblock it first."
        return None
