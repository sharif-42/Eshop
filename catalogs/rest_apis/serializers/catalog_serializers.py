from rest_framework import serializers

from catalogs.models import Catalog
from products.rest_apis.serializers import ProductListSerializer
from rest_utils.fields import image_url

# Formats prices like the model's DecimalField (5 places, rendered as a string).
PRICE_FIELD = serializers.DecimalField(max_digits=12, decimal_places=5)


class CatalogSerializer(serializers.ModelSerializer):
    banner_image = serializers.SerializerMethodField(help_text="Absolute URL, or null.")

    class Meta:
        model = Catalog
        fields = [
            'code',
            'name',
            'description',
            'sort_order',
            'title',
            'short_description',
            'banner_image',
        ]

    def get_banner_image(self, obj):
        return image_url(obj.banner_image, self.context.get("request"))


class CatalogProductSerializer(ProductListSerializer):
    """
    A product inside a catalog: the product list fields plus its current price.

    Expects ``context["prices"]`` as ``{product_id: Decimal}`` for the products being serialized.
    """
    price = serializers.SerializerMethodField()

    class Meta(ProductListSerializer.Meta):
        fields = ProductListSerializer.Meta.fields + ['price']

    def get_price(self, obj):
        return PRICE_FIELD.to_representation(self.context["prices"][obj.id])
