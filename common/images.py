"""Uploaded images are stored no larger than the shop ever shows them, as WebP."""
from io import BytesIO
from pathlib import PurePath

from django.core.files.base import ContentFile
from PIL import Image, ImageOps

# The longest side kept: enough for the largest view (the product page on a wide, sharp screen).
MAX_IMAGE_SIDE = 2000
WEBP_QUALITY = 85


def shrink_upload(field_file):
    """
    A new upload in ``field_file``, scaled down to at most MAX_IMAGE_SIDE a side and stored as
    WebP (transparency kept, phone photos turned upright), as a file to assign to the field; or
    None when there's nothing to do: no file, one already stored, or a WebP small enough already.
    Call it from the model's ``save()`` before saving, so every way in (dashboard, admin) gets it.
    """
    if not field_file or getattr(field_file, "_committed", True):
        return None
    upload = field_file.file
    upload.seek(0)
    with Image.open(upload) as original:
        if original.format == "WEBP" and max(original.size) <= MAX_IMAGE_SIDE:
            upload.seek(0)
            return None  # re-encoding would only lose quality
        image = ImageOps.exif_transpose(original)
        image = image.convert("RGBA" if image.has_transparency_data else "RGB")
        image.thumbnail((MAX_IMAGE_SIDE, MAX_IMAGE_SIDE), Image.Resampling.LANCZOS)
        output = BytesIO()
        image.save(output, "WEBP", quality=WEBP_QUALITY, method=6)
    return ContentFile(output.getvalue(), name=f"{PurePath(field_file.name).stem}.webp")
