import pytest

PASSWORD = "Correct-Horse-42"


@pytest.fixture
def password():
    return PASSWORD


@pytest.fixture
def make_user(django_user_model):
    """Create a user; phone may be in any accepted format."""
    def _make(phone_number="01712345678", password=PASSWORD, **extra):
        return django_user_model.objects.create_user(phone_number, password, **extra)
    return _make


@pytest.fixture
def user(make_user):
    return make_user(email="shopper@example.com")


@pytest.fixture
def area(db):
    from locations.tests.factories import AreaFactory
    return AreaFactory(code="test-area", name="Test Area", bn_name="পরীক্ষা")
