from io import BytesIO

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from PIL import Image

from catalogs.tests.factories import CatalogImageFactory
from common.images import MAX_IMAGE_SIDE
from products.tests.factories import ProductImageFactory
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


def uploaded_image(name, size, mode="RGB", fmt="PNG"):
    buffer = BytesIO()
    Image.new(mode, size, (200, 100, 50, 0) if mode == "RGBA" else (200, 100, 50)).save(buffer, fmt)
    return SimpleUploadedFile(name, buffer.getvalue())


@pytest.mark.django_db
class TestImageUploads:
    """Every stored image is at most MAX_IMAGE_SIDE a side, as WebP."""

    def test_a_large_photo_is_scaled_down_to_webp(self):
        image = ProductImageFactory(image=uploaded_image("big.png", (3840, 2560)))

        assert image.image.name.endswith("/big.webp")
        with Image.open(image.image.path) as stored:
            assert (stored.format, stored.size) == ("WEBP", (MAX_IMAGE_SIDE, 1333))

    def test_transparency_is_kept(self):
        image = CatalogImageFactory(image=uploaded_image("logo.png", (40, 40), mode="RGBA"))

        with Image.open(image.image.path) as stored:
            assert stored.mode == "RGBA" and stored.getpixel((0, 0))[3] == 0

    def test_a_small_webp_is_stored_as_it_is(self):
        upload = uploaded_image("small.webp", (800, 800), fmt="WEBP")
        sent = upload.read()
        upload.seek(0)

        image = ProductImageFactory(image=upload)

        assert image.image.name.endswith("/small.webp")
        with open(image.image.path, "rb") as stored:
            assert stored.read() == sent

    def test_saving_again_leaves_the_stored_file_alone(self):
        image = ProductImageFactory(image=uploaded_image("big.png", (2400, 2400)))
        name = image.image.name

        image.alt_text = "Front"
        image.save()

        assert image.image.name == name
