from rest_framework import serializers

from orders.constants import OrderStatus
from orders.models import Order, OrderItem
from users.rest_apis.serializers import AddressWriteSerializer


class CheckoutSerializer(serializers.Serializer):
    """Without `address`, the order goes to the user's saved address."""
    note = serializers.CharField(required=False, allow_blank=True, max_length=1000, default="")
    address = AddressWriteSerializer(required=False, help_text="A new delivery address for this order.")
    save_as_default = serializers.BooleanField(
        required=False, default=False, help_text="Also save `address` as the user's default address.",
    )

    def validate(self, attrs):
        if attrs["save_as_default"] and "address" not in attrs:
            raise serializers.ValidationError({"save_as_default": ["Only allowed with a new address."]})
        return attrs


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
            'subtotal',
            'delivery_charge',
            'total',
            'created_at',
        ]


class OrderDetailsSerializer(serializers.ModelSerializer):
    items = OrderItemSerializer(many=True, read_only=True)
    timeline = serializers.SerializerMethodField(help_text="Each status the order reached, oldest first: [{status, at}].")
    can_cancel = serializers.SerializerMethodField(help_text="The customer can cancel it now (only while pending).")
    delivery_address = serializers.SerializerMethodField(
        help_text="The address copied at checkout; null for orders placed before addresses existed.",
    )

    class Meta:
        model = Order
        fields = [
            'uuid',
            'status',
            'note',
            'delivery_address',
            'courier_name',
            'tracking_number',
            'cancellation_reason',
            'timeline',
            'can_cancel',
            'subtotal',
            'delivery_charge',
            'total',
            'items',
            'created_at',
            'updated_at',
        ]

    def get_timeline(self, obj):
        at = serializers.DateTimeField().to_representation
        return [{"status": change.status, "at": at(change.created_at)} for change in obj.status_changes.all()]

    def get_can_cancel(self, obj):
        return obj.status == OrderStatus.PENDING

    def get_delivery_address(self, obj):
        if not obj.recipient_name:
            return None
        return {
            "recipient_name": obj.recipient_name,
            "phone_number": obj.phone_number,
            "address_line": obj.address_line,
            "postcode": obj.postcode,
            "area": {"name": obj.area_name, "bn_name": obj.area_bn_name},
            "district": {"name": obj.district_name, "bn_name": obj.district_bn_name},
            "division": {"name": obj.division_name, "bn_name": obj.division_bn_name},
        }
