from rest_framework import serializers

from products.models import Product
from rest_utils.fields import product_images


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
    images = serializers.SerializerMethodField(help_text="All images in order: [{url, alt}]; the first is the main image.")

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
        ]

    def get_images(self, obj):
        return product_images(obj, self.context.get("request"))
