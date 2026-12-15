from rest_framework import generics, status
from rest_framework.fields import DateTimeField
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from common.paginations import BasePageNumberPagination
from products.services import ProductService
from wishlists.rest_apis.serializers import WishlistAddSerializer, WishlistItemSerializer
from wishlists.services import WishlistService


class WishlistApiView(generics.ListAPIView):
    """GET: the user's saved products, last added first. POST: save a product (safe to repeat)."""
    permission_classes = [IsAuthenticated]
    serializer_class = WishlistItemSerializer
    service_class = WishlistService
    product_service_class = ProductService
    pagination_class = BasePageNumberPagination

    def list(self, request, *args, **kwargs):
        products = self.product_service_class().get_active_product_list(user=request.user, saved_by=request.user)
        page = self.paginate_queryset(products)
        return self.get_paginated_response(self.get_serializer(page, many=True).data)

    def post(self, request, *args, **kwargs):
        serializer = WishlistAddSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        code = serializer.validated_data["product_code"]
        item, created = self.service_class().add(request.user, code)
        return Response(
            {"product_code": code, "added_at": DateTimeField().to_representation(item.created_at)},
            status=status.HTTP_201_CREATED if created else status.HTTP_200_OK,
        )


class WishlistItemApiView(generics.GenericAPIView):
    """DELETE: unsave a product (safe to repeat)."""
    permission_classes = [IsAuthenticated]
    service_class = WishlistService

    def delete(self, request, *args, **kwargs):
        self.service_class().remove(request.user, kwargs["product_code"])
        return Response(status=status.HTTP_204_NO_CONTENT)

