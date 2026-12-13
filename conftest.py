import pytest
from django.core.cache import cache


@pytest.fixture(autouse=True)
def clear_cache():
    """Services cache model instances; keep tests from leaking state into each other."""
    cache.clear()
    yield
    cache.clear()
