from django.conf import settings
from django.db import models
from django.utils.translation import gettext_lazy as _


class UserLoginLog(models.Model):
    """One API login attempt, successful or not."""
    identifier = models.CharField(
        max_length=255,
        help_text=_("Phone number (normalized) or email (lowercased) used for the attempt."),
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="login_logs",
        help_text=_("The user the identifier matched, if any."),
    )
    is_successful = models.BooleanField(
        default=True,
        help_text=_('True denotes that the login was successful'),
    )
    attempted_time = models.DateTimeField(_('time attempted'), auto_now_add=True)
    ip_address = models.GenericIPAddressField(
        _('IP address'),
        help_text=_('The IP from which the login was attempted'),
        blank=True, null=True,
    )
    user_agent = models.CharField(
        max_length=255,
        blank=True,
        default="",
        help_text=_('The User-Agent header of the attempt, truncated to fit.'),
    )

    class Meta:
        ordering = ('-id',)
        verbose_name = 'User Login Log'
        verbose_name_plural = 'User Login Logs'
        indexes = [models.Index(fields=["identifier", "attempted_time"])]

    def __str__(self):
        return f"{self.identifier} - {self.is_successful}"
