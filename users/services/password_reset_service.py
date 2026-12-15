import hashlib
import hmac
import secrets
from datetime import timedelta

from django.conf import settings
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction
from django.utils import timezone
from rest_framework_simplejwt.token_blacklist.models import BlacklistedToken, OutstandingToken

from notifications.models.sms_message import SmsKind
from notifications.services import SmsService
from rest_utils.exceptions import InvalidInputException
from users.authentication import user_can_authenticate
from users.exceptions import InvalidResetCodeException
from users.models import PasswordResetCode, User, UserLoginLog

CODE_LIFETIME = timedelta(minutes=5)
RESEND_AFTER = timedelta(seconds=60)
MAX_CODES_PER_HOUR = 5
MAX_ATTEMPTS = 5


class PasswordResetService:
    """
    Password reset by a 6-digit SMS code. Requests answer the same whether or not the number has
    an account, so nobody can find out which numbers are registered.
    """
    model = PasswordResetCode
    sms_service_class = SmsService

    def request_code(self, phone_number):
        """Send a code if the number belongs to an account that may log in and the limits allow it."""
        user = User.objects.filter(phone_number=phone_number).first()
        if not user_can_authenticate(user) or not self._may_send(user):
            return
        code = f"{secrets.randbelow(10 ** 6):06d}"
        now = timezone.now()
        with transaction.atomic():
            # Only the newest code works.
            self.model.objects.filter(user=user, used_at__isnull=True).update(used_at=now)
            self.model.objects.create(user=user, code_hash=self._hash(user, code), expires_at=now + CODE_LIFETIME)
        minutes = int(CODE_LIFETIME.total_seconds() // 60)
        text = (
            f"{settings.SHOP_NAME}: আপনার পাসওয়ার্ড রিসেট কোড {code}। "
            f"কোডটি {minutes} মিনিট পর্যন্ত কাজ করবে। কাউকে এই কোড দেবেন না।"
        )
        self.sms_service_class().send(user.phone_number, text, SmsKind.PASSWORD_RESET, secret=code)

    def confirm(self, phone_number, code, new_password, ip_address=None, user_agent=""):
        """
        Set ``new_password`` if ``code`` is the user's live code. Logs the user out everywhere and
        returns the user. Any problem with the code raises InvalidResetCodeException.
        """
        user = User.objects.filter(phone_number=phone_number).first()
        if not user_can_authenticate(user):
            raise InvalidResetCodeException()
        # Checked before the code, so a weak password doesn't use up a try.
        try:
            validate_password(new_password, user=user)
        except DjangoValidationError as error:
            raise InvalidInputException(errors={"new_password": error.messages})

        if not self._use_code(user, code):
            raise InvalidResetCodeException()

        now = timezone.now()
        user.set_password(new_password)
        user.password_changed_at = now
        user.save(update_fields=["password", "password_changed_at"])
        self._log_out_everywhere(user)
        UserLoginLog.objects.create(
            identifier=user.phone_number, user=user, ip_address=ip_address,
            user_agent=(user_agent or "")[:255], is_successful=True,
        )
        return user

    def _use_code(self, user, code) -> bool:
        """Check ``code`` against the live code, counting the try; marks it used on success."""
        now = timezone.now()
        with transaction.atomic():
            # Locked, so parallel guesses can't exceed MAX_ATTEMPTS.
            live = (
                self.model.objects.select_for_update()
                .filter(user=user, used_at__isnull=True, expires_at__gt=now).first()
            )
            if live is None:
                return False
            if hmac.compare_digest(live.code_hash, self._hash(user, code)):
                live.used_at = now
                live.save(update_fields=["used_at"])
                return True
            live.attempts += 1
            if live.attempts >= MAX_ATTEMPTS:
                live.used_at = now  # spent: request a new one
            live.save(update_fields=["attempts", "used_at"])
            return False

    def _may_send(self, user) -> bool:
        """At most one code per RESEND_AFTER and MAX_CODES_PER_HOUR per hour."""
        now = timezone.now()
        recent = self.model.objects.filter(user=user, created_at__gte=now - timedelta(hours=1))
        if recent.filter(created_at__gte=now - RESEND_AFTER).exists():
            return False
        return recent.count() < MAX_CODES_PER_HOUR

    @staticmethod
    def _hash(user, code) -> str:
        message = f"password-reset:{user.pk}:{code}".encode()
        return hmac.new(settings.SECRET_KEY.encode(), message, hashlib.sha256).hexdigest()

    @staticmethod
    def _log_out_everywhere(user):
        """Blacklist every refresh token the user holds. Access tokens fail via password_changed_at."""
        for token in OutstandingToken.objects.filter(user=user):
            BlacklistedToken.objects.get_or_create(token=token)
