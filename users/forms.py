from django import forms
from django.contrib.auth.forms import AdminUserCreationForm, UserChangeForm as BaseUserChangeForm
from django.core.exceptions import ValidationError

from users.models import User
from users.models.users import normalize_email_address
from users.utils import normalize_phone


class NormalizeContactFieldsMixin:
    """Store phone as +8801XXXXXXXXX and email lowercased, whatever staff type in the admin."""

    def clean_phone_number(self):
        try:
            return normalize_phone(self.cleaned_data.get("phone_number"))
        except ValidationError as error:
            raise forms.ValidationError(error.messages)

    def clean_email(self):
        return normalize_email_address(self.cleaned_data.get("email"))


class UserCreationForm(NormalizeContactFieldsMixin, AdminUserCreationForm):
    class Meta(AdminUserCreationForm.Meta):
        model = User
        fields = ("phone_number", "email", "first_name", "last_name")
        field_classes = {}


class UserChangeForm(NormalizeContactFieldsMixin, BaseUserChangeForm):
    class Meta(BaseUserChangeForm.Meta):
        model = User
        fields = "__all__"
        field_classes = {}
