from rest_framework import serializers

from products.rest_apis.serializers import ProductListSerializer
from products.services import VariantService


def money_field():
    """Money rendered like the price DecimalFields: 5 places, as a string. No digit cap for totals."""
    return serializers.DecimalField(max_digits=None, decimal_places=5, read_only=True)


class CartVariantSerializer(serializers.Serializer):
    code = serializers.CharField(read_only=True, help_text="Use in the cart item URLs; the product code for a product without options.")
    name = serializers.CharField(read_only=True, help_text='e.g. "M / Red"; empty for a product without options.')
    options = serializers.SerializerMethodField(help_text='{option name: value}, e.g. {"Size": "M", "Colour": "Red"}.')

    def get_options(self, obj):
        return VariantService.variant_options(obj)


class CartItemSerializer(serializers.Serializer):
    product = ProductListSerializer(read_only=True)
    variant = CartVariantSerializer(read_only=True)
    quantity = serializers.IntegerField(read_only=True)
    price = money_field()
    regular_price = serializers.DecimalField(
        max_digits=None, decimal_places=5, read_only=True, allow_null=True,
        help_text="Usual unit price, only while a lower set price (a sale) runs; null otherwise.",
    )
    line_total = money_field()
    available = serializers.BooleanField(read_only=True)
    available_quantity = serializers.IntegerField(
        read_only=True, allow_null=True,
        help_text="Set only when the quantity is above what can be ordered: how many can.",
    )


class CartSerializer(serializers.Serializer):
    """Shapes ``CartService.get_cart_summary`` output, plus the delivery charge."""
    cart_token = serializers.UUIDField(read_only=True, allow_null=True)
    items = CartItemSerializer(many=True, read_only=True)
    total = money_field()
    savings = serializers.DecimalField(
        max_digits=None, decimal_places=5, read_only=True,
        help_text="Sum over available items of (regular_price - price) x quantity; 0 when nothing is on sale.",
    )
    delivery_charge = serializers.DecimalField(
        max_digits=None, decimal_places=5, read_only=True, allow_null=True,
        help_text="Estimate: the default option that serves every district; null when none does.",
    )


class CartItemCreateSerializer(serializers.Serializer):
    variant_code = serializers.CharField(max_length=128, required=False, help_text="The variant to add.")
    product_code = serializers.CharField(
        max_length=256, required=False, help_text="Instead of variant_code, for a product without options.",
    )
    quantity = serializers.IntegerField(min_value=1)

    def validate(self, attrs):
        if not attrs.get("variant_code") and not attrs.get("product_code"):
            raise serializers.ValidationError({"variant_code": ["Send variant_code (or product_code for a product without options)."]})
        return attrs


class CartItemUpdateSerializer(serializers.Serializer):
    quantity = serializers.IntegerField(min_value=1)
