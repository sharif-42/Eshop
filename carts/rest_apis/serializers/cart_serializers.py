from rest_framework import serializers

from products.rest_apis.serializers import ProductListSerializer


def money_field():
    """Money rendered like the price DecimalFields: 5 places, as a string. No digit cap for totals."""
    return serializers.DecimalField(max_digits=None, decimal_places=5, read_only=True)


class CartItemSerializer(serializers.Serializer):
    product = ProductListSerializer(read_only=True)
    quantity = serializers.IntegerField(read_only=True)
    price = money_field()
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
    delivery_charge = serializers.DecimalField(
        max_digits=None, decimal_places=5, read_only=True, allow_null=True,
        help_text="Estimate: the default option that serves every district; null when none does.",
    )


class CartItemCreateSerializer(serializers.Serializer):
    product_code = serializers.CharField(max_length=256)
    quantity = serializers.IntegerField(min_value=1)


class CartItemUpdateSerializer(serializers.Serializer):
    quantity = serializers.IntegerField(min_value=1)
