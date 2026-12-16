from django.contrib.auth.models import update_last_login
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ObjectDoesNotExist, ValidationError as DjangoValidationError
from django.db import IntegrityError, transaction
from rest_framework.exceptions import AuthenticationFailed
from rest_framework_simplejwt.exceptions import TokenBackendError, TokenError
from rest_framework_simplejwt.serializers import TokenRefreshSerializer
from rest_framework_simplejwt.state import token_backend
from rest_framework_simplejwt.token_blacklist.models import BlacklistedToken
from rest_framework_simplejwt.tokens import RefreshToken

from rest_utils.exceptions import InvalidInputException
from users.exceptions import (
    AccountBlockedException,
    EmailAlreadyExistsException,
    InvalidCredentialsException,
    InvalidTokenException,
    NotStaffException,
    PhoneAlreadyExistsException,
)
from users.models import User, UserLoginLog
from users.models.user_login_log import LoginSource
from users.models.users import normalize_email_address
from users.utils import normalize_phone
from users.services.user_service import UserService

USER_AGENT_MAX_LENGTH = 255


class AuthService:
    model = User
    user_service_class = UserService

    # ---- signup ------------------------------------------------------------

    def signup(self, phone_number, password, email=None, first_name="", last_name=""):
        """Create an account and log it in. Returns ``(user, tokens)``."""
        phone_number = normalize_phone(phone_number)
        email = normalize_email_address(email)
        self._ensure_available(phone_number, email)

        candidate = self.model(phone_number=phone_number, email=email, first_name=first_name, last_name=last_name)
        try:
            validate_password(password, user=candidate)
        except DjangoValidationError as error:
            raise InvalidInputException(errors={"password": error.messages})

        try:
            with transaction.atomic():
                user = self.model.objects.create_user(
                    phone_number, password, email=email, first_name=first_name, last_name=last_name
                )
        except IntegrityError:
            # A concurrent signup took the phone or email between the check and the insert.
            self._ensure_available(phone_number, email)
            raise
        return user, self.issue_tokens(user)

    def _ensure_available(self, phone_number, email):
        if self.model.objects.filter(phone_number=phone_number).exists():
            raise PhoneAlreadyExistsException()
        if email and self.model.objects.filter(email__iexact=email).exists():
            raise EmailAlreadyExistsException()

    # ---- login -------------------------------------------------------------

    def login(self, identifier, password, ip_address=None, user_agent=""):
        """Check the credentials (``check_credentials``) and return ``(user, tokens)``."""
        user = self.check_credentials(identifier, password, ip_address, user_agent)
        return user, self.issue_tokens(user)

    def check_credentials(self, identifier, password, ip_address=None, user_agent="",
                          source=LoginSource.API, staff_only=False):
        """
        Return the user if the credentials are right and the account may log in. Every attempt is
        logged with its ``source``.

        Unknown identifier, wrong password and inactive account all raise the same
        ``InvalidCredentialsException``; a blocked account (and, with ``staff_only``, a non-staff
        one) is only revealed after the correct password.
        """
        user = self.user_service_class().get_by_identifier(identifier)
        log = UserLoginLog(
            identifier=(self.user_service_class.normalize_identifier(identifier) or str(identifier).strip())[:255],
            user=user,
            ip_address=ip_address,
            user_agent=(user_agent or "")[:USER_AGENT_MAX_LENGTH],
            source=source,
        )

        if user is None:
            self.model().set_password(password)  # same hashing time as a wrong password
        if user is None or not user.check_password(password) or not user.is_active:
            self._save_log(log, successful=False)
            raise InvalidCredentialsException()
        if user.is_blocked:
            self._save_log(log, successful=False)
            raise AccountBlockedException()
        if staff_only and not user.is_staff:
            self._save_log(log, successful=False)
            raise NotStaffException()

        update_last_login(None, user)
        self._save_log(log, successful=True)
        return user

    @staticmethod
    def _save_log(log, successful):
        log.is_successful = successful
        log.save()

    # ---- tokens ------------------------------------------------------------

    @staticmethod
    def issue_tokens(user) -> dict:
        refresh = RefreshToken.for_user(user)
        return {"access": str(refresh.access_token), "refresh": str(refresh)}

    def refresh(self, refresh) -> dict:
        """
        New access token and (rotated) refresh token, via simplejwt's serializer so the
        SIMPLE_JWT settings apply. The old refresh token is blacklisted. Blocked, inactive or
        deleted users and bad tokens all raise ``InvalidTokenException``.
        """
        serializer = TokenRefreshSerializer(data={"refresh": refresh})
        try:
            serializer.is_valid(raise_exception=True)
        except (TokenError, AuthenticationFailed, ObjectDoesNotExist):
            raise InvalidTokenException()
        return serializer.validated_data

    def logout(self, refresh):
        """Blacklist the refresh token. Logging out twice is harmless."""
        try:
            token = RefreshToken(refresh)
        except TokenError:
            if self._is_blacklisted(refresh):
                return
            raise InvalidTokenException()
        token.blacklist()

    @staticmethod
    def _is_blacklisted(refresh) -> bool:
        """True if ``refresh`` is a genuine (signed, unexpired) token that is already blacklisted."""
        try:
            payload = token_backend.decode(refresh, verify=True)
        except TokenBackendError:
            return False
        return BlacklistedToken.objects.filter(token__jti=payload.get("jti")).exists()
