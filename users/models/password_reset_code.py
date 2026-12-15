from django.conf import settings
from django.db import models


class PasswordResetCode(models.Model):
    """
    A one-time code sent by SMS to reset a password. Only its HMAC is stored. A code is spent when
    used, when too many wrong tries are made, or when a newer code is requested.
    """

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="password_reset_codes")
    code_hash = models.CharField(max_length=64)
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField()
    attempts = models.PositiveSmallIntegerField(default=0)
    used_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        indexes = [models.Index(fields=["user", "created_at"])]

    def __str__(self):
        return f"reset code for {self.user_id} at {self.created_at:%Y-%m-%d %H:%M}"
