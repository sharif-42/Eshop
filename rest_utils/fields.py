"""Helpers for rendering images and prices in API responses."""
from rest_framework import serializers

# Formats prices like the model's DecimalField (5 places, rendered as a string).
_PRICE_FIELD = serializers.DecimalField(max_digits=12, decimal_places=5)


def image_url(field_file, request=None):
    """Absolute URL of an uploaded file (relative without a request), or ``None`` when empty."""
    if not field_file:
        return None
    url = field_file.url
    return request.build_absolute_uri(url) if request is not None else url


def product_images(product, request=None):
    """All of the product's images in order, as ``[{url, alt}]``. Uses a ``prefetch_related("images")`` when present."""
    return [{"url": image_url(image.image, request), "alt": image.alt_text} for image in product.images.all()]


def format_price(amount):
    """A price as the API renders it: a string with 5 decimal places."""
    return _PRICE_FIELD.to_representation(amount)
