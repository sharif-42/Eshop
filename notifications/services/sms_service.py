import logging

from notifications.backends import SmsSendError, get_backend
from notifications.models import SmsMessage
from notifications.models.sms_message import SmsStatus

logger = logging.getLogger("notifications.sms")


class SmsService:
    model = SmsMessage

    def send(self, phone_number, text, kind, *, order=None, secret=None) -> SmsMessage:
        """
        Send and log one SMS. A provider failure is logged as ``failed`` and never raised, so an
        SMS problem can't break the action that caused it. ``secret`` (e.g. a reset code) is
        masked in the stored text.
        """
        status, error, provider_id = SmsStatus.SENT, "", ""
        try:
            provider_id = get_backend().send(phone_number, text) or ""
        except SmsSendError as exc:
            status, error = SmsStatus.FAILED, str(exc)[:255]
            logger.warning("SMS %s to %s failed: %s", kind, phone_number, exc)
        except Exception as exc:  # a provider bug must not break the checkout or status change either
            status, error = SmsStatus.FAILED, f"{type(exc).__name__}: {exc}"[:255]
            logger.exception("SMS %s to %s crashed", kind, phone_number)
        stored = text.replace(secret, "*" * len(secret)) if secret else text
        return self.model.objects.create(
            phone_number=phone_number, kind=kind, text=stored, status=status, error=error,
            provider_message_id=provider_id[:128], order=order,
        )
