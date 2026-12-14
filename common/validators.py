from django.core.exceptions import ValidationError
from django.core.validators import FileExtensionValidator
from django.utils.translation import gettext_lazy as _

MAX_IMAGE_SIZE_MB = 5


def validate_image_size(file):
    if file.size > MAX_IMAGE_SIZE_MB * 1024 * 1024:
        raise ValidationError(_("Image must be at most %(size)s MB."), params={"size": MAX_IMAGE_SIZE_MB})


# For every uploaded image: allowed formats and maximum size. ImageField also checks it is a real image.
IMAGE_VALIDATORS = [FileExtensionValidator(["jpg", "jpeg", "png", "webp"]), validate_image_size]
