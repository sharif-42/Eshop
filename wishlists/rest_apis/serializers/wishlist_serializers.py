from rest_framework import serializers

from products.rest_apis.serializers import ProductListItemSerializer


class WishlistAddSerializer(serializers.Serializer):
    product_code = serializers.CharField(max_length=256)


class WishlistItemSerializer(serializers.Serializer):
    """A saved product: expects products from ProductService.get_active_product_list(saved_by=user)."""
    product = ProductListItemSerializer(source="*", read_only=True)
    added_at = serializers.DateTimeField(read_only=True)
