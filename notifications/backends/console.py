import logging

from .base import BaseSmsBackend

logger = logging.getLogger("notifications.sms")


class ConsoleSmsBackend(BaseSmsBackend):
    """Local development: logs the message instead of sending it (shows in the django container's output)."""

    def send(self, phone_number, text):
        logger.warning("SMS to %s: %s", phone_number, text)
        return ""
