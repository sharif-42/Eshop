import pytest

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
