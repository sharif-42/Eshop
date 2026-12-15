from django.contrib.auth.models import AbstractBaseUser, BaseUserManager, PermissionsMixin
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models.functions import Lower
from django.utils.translation import gettext_lazy as _

from users.utils import normalize_phone, validate_bd_mobile


def normalize_email_address(email):
    """Lowercase the whole address; blank becomes ``None`` so it doesn't collide in the unique constraint."""
    email = (email or "").strip().lower()
    return email or None


class UserManager(BaseUserManager):
    def create_user(self, phone_number, password=None, **extra_fields):
        if not phone_number:
            raise ValueError("Users must have a phone number.")
        extra_fields["email"] = normalize_email_address(extra_fields.get("email"))
        user = self.model(phone_number=normalize_phone(phone_number), **extra_fields)
        user.set_password(password)  # None gives an unusable password
        user.save(using=self._db)
        return user

    def create_superuser(self, phone_number, password, **extra_fields):
        for flag in ("is_staff", "is_superuser"):
            if extra_fields.setdefault(flag, True) is not True:
                raise ValueError(f"Superuser must have {flag}=True.")
        return self.create_user(phone_number, password, **extra_fields)


class User(AbstractBaseUser, PermissionsMixin):
    phone_number = models.CharField(
        verbose_name=_("Phone number"),
        max_length=14,
        unique=True,
        validators=[validate_bd_mobile],
        help_text=_("Bangladeshi mobile number, stored as +8801XXXXXXXXX. Used to log in."),
    )
    email = models.EmailField(
        verbose_name=_("Email address"),
        max_length=255,
        null=True,
        blank=True,
        help_text=_("Optional. Unique regardless of case; can also be used to log in."),
    )
    first_name = models.CharField(max_length=255, blank=True, help_text=_("User first name"))
    last_name = models.CharField(max_length=255, blank=True, help_text=_("User last/nick name"))

    is_staff = models.BooleanField(
        _("staff status"),
        default=False,
        help_text=_("Designates whether the user can log into this admin site."),
    )
    is_active = models.BooleanField(
        _("is_active"),
        default=True,
        help_text=_(
            "Designates whether this user should be treated as active. "
            "Unselect this instead of deleting accounts."
        ),
    )
    is_blocked = models.BooleanField(
        default=False,
        help_text=_('User is blocked by authority for some reasons.'),
    )

    password_changed_at = models.DateTimeField(
        null=True, blank=True, editable=False,
        help_text=_("Last password reset. Access tokens issued before it no longer work."),
    )

    joined_date = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    objects = UserManager()
    EMAIL_FIELD = "email"
    USERNAME_FIELD = "phone_number"
    REQUIRED_FIELDS = []

    class Meta:
        verbose_name = _("user")
        verbose_name_plural = _("users")
        ordering = ('-id',)
        constraints = [
            models.UniqueConstraint(
                Lower("email"),
                name="user_email_ci_unique",
                violation_error_message=_("A user with this email already exists."),
            ),
        ]

    def clean(self):
        super().clean()
        if self.phone_number:
            try:
                self.phone_number = normalize_phone(self.phone_number)
            except ValidationError as error:
                raise ValidationError({"phone_number": error.messages})
        self.email = normalize_email_address(self.email)

    def get_full_name(self):
        """Return the first_name plus the last_name, with a space in between."""
        return f"{self.first_name} {self.last_name}".strip()

    def get_short_name(self):
        """Return the short name for the user."""
        return self.first_name

    def __str__(self):
        return self.phone_number
