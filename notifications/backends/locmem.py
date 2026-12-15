from .base import BaseSmsBackend

# Messages sent by LocmemSmsBackend, oldest first, as (phone_number, text). Tests clear it.
outbox = []


class LocmemSmsBackend(BaseSmsBackend):
    """Tests: keeps messages in ``notifications.backends.outbox``, like Django's mail.outbox."""

    def send(self, phone_number, text):
        outbox.append((phone_number, text))
        return f"locmem-{len(outbox)}"
