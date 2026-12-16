from users.models import User


class StaffQueries:
    """Accounts with dashboard access."""

    @staticmethod
    def list_staff():
        """Staff accounts, superusers first, then by name."""
        return list(User.objects.filter(is_staff=True)
                    .order_by("-is_superuser", "first_name", "last_name", "phone_number"))

    @staticmethod
    def find_user(pk) -> User | None:
        return User.objects.filter(pk=pk).first()
