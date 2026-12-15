class SmsSendError(Exception):
    """The provider refused or couldn't be reached; the message says why."""


class BaseSmsBackend:
    def send(self, phone_number: str, text: str) -> str:
        """Send ``text`` to ``phone_number`` (+8801XXXXXXXXX). Returns the provider's message id, or ""."""
        raise NotImplementedError
