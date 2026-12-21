import pytest
from django.core.cache import cache
from rest_framework.throttling import ScopedRateThrottle

FRONTEND = "http://localhost:5173"


@pytest.mark.django_db
class TestCors:
    @pytest.fixture(autouse=True)
    def allowed_origins(self, settings):
        settings.CORS_ALLOWED_ORIGINS = [FRONTEND]

    def preflight(self, client, origin, path="/api/v1/carts/items/"):
        return client.options(
            path,
            HTTP_ORIGIN=origin,
            HTTP_ACCESS_CONTROL_REQUEST_METHOD="POST",
            HTTP_ACCESS_CONTROL_REQUEST_HEADERS="authorization, content-type, x-cart-token",
        )

    def test_allowed_origin_may_send_auth_and_cart_token_headers(self, client):
        response = self.preflight(client, FRONTEND)

        assert response["Access-Control-Allow-Origin"] == FRONTEND
        allowed = response["Access-Control-Allow-Headers"]
        assert "authorization" in allowed and "x-cart-token" in allowed

    def test_unlisted_origin_gets_no_cors_headers(self, client):
        response = self.preflight(client, "https://evil.example")

        assert "Access-Control-Allow-Origin" not in response

    def test_admin_is_not_exposed_cross_origin(self, client):
        response = self.preflight(client, FRONTEND, path="/admin/login/")

        assert "Access-Control-Allow-Origin" not in response


GUEST_CHECKOUT_URL = "/api/v1/orders/guest/"
SECRET = "storefront-test-secret"


@pytest.mark.django_db
class TestClientIp:
    """The storefront relays every shopper, so its X-Client-IP counts only with the shared secret."""

    @pytest.fixture(autouse=True)
    def tight_limit(self, settings, monkeypatch):
        settings.STOREFRONT_PROXY_SECRET = SECRET
        monkeypatch.setitem(ScopedRateThrottle.THROTTLE_RATES, "guest_checkout", "1/hour")
        cache.clear()
        yield
        cache.clear()

    def post(self, client, **headers):
        return client.post(GUEST_CHECKOUT_URL, {}, content_type="application/json", headers=headers).status_code

    def test_each_shopper_has_their_own_limit(self, client):
        first = self.post(client, **{"X-Storefront-Secret": SECRET, "X-Client-IP": "203.0.113.5"})
        again = self.post(client, **{"X-Storefront-Secret": SECRET, "X-Client-IP": "203.0.113.5"})
        other = self.post(client, **{"X-Storefront-Secret": SECRET, "X-Client-IP": "2001:db8::7"})

        assert (first, again, other) == (400, 429, 400)

    @pytest.mark.parametrize("headers", [
        {"X-Client-IP": "203.0.113.5"},
        {"X-Storefront-Secret": "wrong", "X-Client-IP": "203.0.113.5"},
        {"X-Storefront-Secret": SECRET, "X-Client-IP": "not-an-ip"},
    ])
    def test_without_the_secret_or_a_real_address_it_is_the_connecting_ip(self, client, headers):
        self.post(client, **{"X-Client-IP": "198.51.100.1"})

        assert self.post(client, **headers) == 429

    def test_without_the_setting_the_header_is_ignored(self, client, settings):
        settings.STOREFRONT_PROXY_SECRET = ""
        self.post(client, **{"X-Storefront-Secret": "", "X-Client-IP": "203.0.113.5"})

        assert self.post(client, **{"X-Storefront-Secret": "", "X-Client-IP": "203.0.113.9"}) == 429
