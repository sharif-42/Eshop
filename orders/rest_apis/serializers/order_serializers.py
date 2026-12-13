from rest_framework import serializers

from orders.models import Order, OrderItem


class CheckoutSerializer(serializers.Serializer):
    note = serializers.CharField(required=False, allow_blank=True, max_length=1000, default="")


class OrderItemSerializer(serializers.ModelSerializer):
    class Meta:
        model = OrderItem
        fields = [
            'product_code',
            'product_name',
            'unit_price',
            'quantity',
            'line_total',
        ]


class OrderListSerializer(serializers.ModelSerializer):
    class Meta:
        model = Order
        fields = [
            'uuid',
            'status',
            'total',
            'created_at',
        ]


class OrderDetailsSerializer(serializers.ModelSerializer):
    items = OrderItemSerializer(many=True, read_only=True)

    class Meta:
        model = Order
        fields = [
            'uuid',
            'status',
            'note',
            'total',
            'items',
            'created_at',
            'updated_at',
        ]
