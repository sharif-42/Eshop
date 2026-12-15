from io import BytesIO

import pytest
from PIL import Image
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.cache import cache

from notifications.backends import outbox


@pytest.fixture(autouse=True)
def clear_cache():
    """Services cache model instances; keep tests from leaking state into each other."""
    cache.clear()
    yield
    cache.clear()


@pytest.fixture(autouse=True)
def sms_outbox():
    """SMS sent during a test (the test settings use the locmem backend), as (phone, text)."""
    outbox.clear()
    yield outbox
    outbox.clear()


@pytest.fixture(autouse=True)
def media_root(settings, tmp_path):
    """Uploaded files go to a temporary folder, never into the repo's media/."""
    settings.MEDIA_ROOT = tmp_path / "media"
    return settings.MEDIA_ROOT


@pytest.fixture
def image_file():
    """A tiny real PNG upload: ``image_file("banner.png")``."""
    def _make(name="image.png"):
        buffer = BytesIO()
        Image.new("RGB", (2, 2), "red").save(buffer, "PNG")
        return SimpleUploadedFile(name, buffer.getvalue(), content_type="image/png")
    return _make
