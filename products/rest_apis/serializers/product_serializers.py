from rest_framework import serializers

from inventory.services import StockService
from products.models import Product
from rest_utils.fields import format_price, product_images


class StockFieldsMixin(serializers.Serializer):
    """`in_stock` and `stock_left`. Reads the low-stock threshold once per response."""
    in_stock = serializers.SerializerMethodField(help_text="Can be ordered now (untracked and pre-order products always can).")
    stock_left = serializers.SerializerMethodField(
        help_text="Units left when stock is low (1 to the shop's threshold); null otherwise.",
    )

    def _low_stock_threshold(self):
        root = self.root
        if not hasattr(root, "_cached_low_stock_threshold"):
            root._cached_low_stock_threshold = StockService().get_low_stock_threshold()
        return root._cached_low_stock_threshold

    def get_in_stock(self, obj):
        return StockService().in_stock(obj)

    def get_stock_left(self, obj):
        return StockService().stock_left(obj, self._low_stock_threshold())


class ProductListSerializer(StockFieldsMixin, serializers.ModelSerializer):
    images = serializers.SerializerMethodField(help_text="All images in order: [{url, alt}]; the first is the main image.")

    class Meta:
        model = Product
        fields = [
            'code',
            'name',
            'is_active',
            'short_description',
            'pre_order',
            'in_stock',
            'stock_left',
            'images',
        ]

    def get_images(self, obj):
        return product_images(obj, self.context.get("request"))


class ProductDetailsSerializer(StockFieldsMixin, serializers.ModelSerializer):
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
            'in_stock',
            'stock_left',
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
