from rest_framework import serializers

from orders.constants import OrderStatus, PaymentMethod
from orders.models import DeliveryOption, Order, OrderItem
from users.rest_apis.serializers import AddressWriteSerializer


class CheckoutSerializer(serializers.Serializer):
    """Without `address`, the order goes to the user's saved address."""
    note = serializers.CharField(required=False, allow_blank=True, max_length=1000, default="")
    address = AddressWriteSerializer(required=False, help_text="A new delivery address for this order.")
    save_as_default = serializers.BooleanField(
        required=False, default=False, help_text="Also save `address` as the user's default address.",
    )

    delivery_option = serializers.CharField(
        required=False, max_length=128, help_text="Code from /orders/delivery-options/; the default option without it.",
    )
    payment_method = serializers.ChoiceField(
        choices=PaymentMethod.choices, required=False, default=PaymentMethod.CASH_ON_DELIVERY,
    )

    def validate(self, attrs):
        if attrs["save_as_default"] and "address" not in attrs:
            raise serializers.ValidationError({"save_as_default": ["Only allowed with a new address."]})
        return attrs


class GuestCheckoutSerializer(serializers.Serializer):
    """Checkout without an account: the address is required, and nothing is saved for later."""
    note = serializers.CharField(required=False, allow_blank=True, max_length=1000, default="")
    address = AddressWriteSerializer(help_text="The delivery address; its phone number gets the order's SMS.")
    delivery_option = serializers.CharField(
        required=False, max_length=128, help_text="Code from /orders/delivery-options/; the default option without it.",
    )
    payment_method = serializers.ChoiceField(
        choices=PaymentMethod.choices, required=False, default=PaymentMethod.CASH_ON_DELIVERY,
    )


class DeliveryOptionSerializer(serializers.ModelSerializer):
    is_default = serializers.SerializerMethodField(help_text="The first option in the list: used when checkout names none.")

    class Meta:
        model = DeliveryOption
        fields = ['code', 'name', 'description', 'charge', 'is_default']

    def get_is_default(self, obj):
        return self.context.get("default_pk") == obj.pk


class OrderItemSerializer(serializers.ModelSerializer):
    class Meta:
        model = OrderItem
        fields = [
            'product_code',
            'product_name',
            'variant_code',
            'variant_name',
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
            'payment_status',
            'subtotal',
            'delivery_charge',
            'total',
            'created_at',
        ]


class OrderDetailsSerializer(serializers.ModelSerializer):
    items = OrderItemSerializer(many=True, read_only=True)
    timeline = serializers.SerializerMethodField(help_text="Each status the order reached, oldest first: [{status, at}].")
    can_cancel = serializers.SerializerMethodField(help_text="The customer can cancel it now (only while pending).")
    delivery_option = serializers.SerializerMethodField(
        help_text="{code, name} copied at checkout; null for orders placed before delivery options existed.",
    )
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
            'delivery_option',
            'payment_method',
            'payment_status',
            'paid_at',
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

    def get_delivery_option(self, obj):
        if not obj.delivery_option_code:
            return None
        return {"code": obj.delivery_option_code, "name": obj.delivery_option_name}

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
