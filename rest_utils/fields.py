"""Helpers for rendering uploaded images in API responses."""


def image_url(field_file, request=None):
    """Absolute URL of an uploaded file (relative without a request), or ``None`` when empty."""
    if not field_file:
        return None
    url = field_file.url
    return request.build_absolute_uri(url) if request is not None else url


def product_images(product, request=None):
    """All of the product's images in order, as ``[{url, alt}]``. Uses a ``prefetch_related("images")`` when present."""
    return [{"url": image_url(image.image, request), "alt": image.alt_text} for image in product.images.all()]
