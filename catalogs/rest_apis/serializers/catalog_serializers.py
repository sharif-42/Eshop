from rest_framework import serializers

from catalogs.models import Catalog
from rest_utils.fields import image_url


class CatalogSerializer(serializers.ModelSerializer):
    images = serializers.SerializerMethodField()

    class Meta:
        model = Catalog
        fields = [
            'code',
            'name',
            'description',
            'sort_order',
            'images',
        ]

    def get_images(self, catalog):
        """The catalog's images in order, as ``[{url, alt}]`` with absolute URLs; ``[]`` when none."""
        request = self.context.get("request")
        return [{"url": image_url(image.image, request), "alt": image.alt_text} for image in catalog.images.all()]
