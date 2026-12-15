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


def product_images_prefetch(lookup="images"):
    """Prefetch for ``product_images``: the images with their option tags, in one query."""
    from django.db.models import Prefetch
    from products.models import ProductImage
    return Prefetch(lookup, queryset=ProductImage.objects.select_related("attribute_value__attribute"))


def product_images(product, request=None):
    """
    All of the product's images in order, as ``[{url, alt, option}]``; ``option`` is
    ``{name, value}`` for an image tagged with an attribute value, else ``None``. Uses
    ``product_images_prefetch()`` when present.
    """
    prefetched = "images" in getattr(product, "_prefetched_objects_cache", {})
    images = product.images.all() if prefetched else product.images.select_related("attribute_value__attribute")
    return [
        {"url": image_url(image.image, request), "alt": image.alt_text, "option": _image_option(image)}
        for image in images
    ]


def _image_option(image):
    value = image.attribute_value
    return None if value is None else {"name": value.attribute.name, "value": value.value}


def format_price(amount):
    """A price as the API renders it: a string with 5 decimal places."""
    return _PRICE_FIELD.to_representation(amount)
