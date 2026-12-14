from rest_framework import serializers

from products.models import Product
from rest_utils.fields import format_price, product_images


class ProductListSerializer(serializers.ModelSerializer):
    images = serializers.SerializerMethodField(help_text="All images in order: [{url, alt}]; the first is the main image.")

    class Meta:
        model = Product
        fields = [
            'code',
            'name',
            'is_active',
            'short_description',
            'pre_order',
            'images',
        ]

    def get_images(self, obj):
        return product_images(obj, self.context.get("request"))


class ProductDetailsSerializer(serializers.ModelSerializer):
    """
    Expects ``context["price"]``, the product's current price as a Decimal, and
    ``context["catalogs"]``, the active catalogs it is in.
    """
    images = serializers.SerializerMethodField(help_text="All images in order: [{url, alt}]; the first is the main image.")
    price = serializers.SerializerMethodField(help_text="Current price: a running sale price, otherwise the default price.")
    catalogs = serializers.SerializerMethodField(help_text="Active catalogs the product is in, in catalog order: [{code, name}].")

    class Meta:
        model = Product
        fields = [
            'code',
            'name',
            'is_active',
            'short_description',
            'long_description',
            'valid_from',
            'valid_until',
            'pre_order',
            'images',
            'price',
            'catalogs',
        ]

    def get_images(self, obj):
        return product_images(obj, self.context.get("request"))

    def get_price(self, obj):
        return format_price(self.context["price"])

    def get_catalogs(self, obj):
        return [{"code": catalog.code, "name": catalog.name} for catalog in self.context["catalogs"]]
