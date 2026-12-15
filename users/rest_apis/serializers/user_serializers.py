from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import serializers

from users.models import User
from users.utils import normalize_phone


class PhoneNumberField(serializers.CharField):
    """Accepts any common Bangladeshi mobile format; returns +8801XXXXXXXXX."""

    def to_internal_value(self, data):
        value = super().to_internal_value(data)
        try:
            return normalize_phone(value)
        except DjangoValidationError as error:
            raise serializers.ValidationError(error.messages)


class UserSerializer(serializers.ModelSerializer):
    """The logged-in user's own profile. No internal id."""

    class Meta:
        model = User
        fields = [
            'phone_number',
            'email',
            'first_name',
            'last_name',
            'joined_date',
        ]


class SignupSerializer(serializers.Serializer):
    phone_number = PhoneNumberField(max_length=32)
    password = serializers.CharField(write_only=True, max_length=128, trim_whitespace=False)
    email = serializers.EmailField(required=False, allow_blank=True, allow_null=True, max_length=255, default=None)
    first_name = serializers.CharField(required=False, allow_blank=True, max_length=255, default="")
    last_name = serializers.CharField(required=False, allow_blank=True, max_length=255, default="")


class LoginSerializer(serializers.Serializer):
    identifier = serializers.CharField(max_length=255, help_text="Phone number or email.")
    password = serializers.CharField(write_only=True, max_length=128, trim_whitespace=False)


class RefreshTokenSerializer(serializers.Serializer):
    refresh = serializers.CharField()


class PasswordResetRequestSerializer(serializers.Serializer):
    phone_number = PhoneNumberField(max_length=32)


class PasswordResetConfirmSerializer(serializers.Serializer):
    phone_number = PhoneNumberField(max_length=32)
    code = serializers.RegexField(r"^\d{6}$", error_messages={"invalid": "Enter the 6-digit code."})
    new_password = serializers.CharField(write_only=True, max_length=128, trim_whitespace=False)
