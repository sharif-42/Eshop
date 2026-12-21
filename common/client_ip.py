"""
The shopper's IP address, for per-IP throttles and login logs.

The storefront's Next.js server calls this API for every shopper, so the connection's address
(REMOTE_ADDR) is the storefront's, shared by everyone. The storefront sends the shopper's address
in ``X-Client-IP`` together with ``X-Storefront-Secret``. The address is used only when the
secret matches ``STOREFRONT_PROXY_SECRET``: anyone can send the header, only the storefront knows
the secret. Without the setting, or with a wrong or missing secret, it's REMOTE_ADDR as before.
"""
import ipaddress
import secrets

from django.conf import settings
from rest_framework.throttling import ScopedRateThrottle

CLIENT_IP_HEADER = "X-Client-IP"
SECRET_HEADER = "X-Storefront-Secret"


def client_ip(request) -> str | None:
    """The shopper's IP when the storefront vouches for it, otherwise the connecting address."""
    secret = getattr(settings, "STOREFRONT_PROXY_SECRET", "")
    sent = request.headers.get(SECRET_HEADER, "")
    if secret and sent and secrets.compare_digest(sent.encode(), secret.encode()):
        forwarded = request.headers.get(CLIENT_IP_HEADER, "").strip()
        try:
            return str(ipaddress.ip_address(forwarded))
        except ValueError:
            pass  # missing or malformed: fall back to the connection
    return request.META.get("REMOTE_ADDR")


class ClientIpScopedRateThrottle(ScopedRateThrottle):
    """ScopedRateThrottle keyed on ``client_ip``, so each shopper has their own limit."""

    def get_ident(self, request):
        return client_ip(request)
