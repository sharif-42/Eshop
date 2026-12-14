from rest_framework import generics, status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from carts.rest_apis.views import CART_TOKEN_HEADER
from carts.services import CartService
from common.paginations import BasePageNumberPagination
from orders.rest_apis.serializers import CheckoutSerializer, OrderDetailsSerializer, OrderListSerializer
from orders.services import OrderService


class OrderListApiView(generics.ListAPIView):
    """GET: the user's orders, newest first. POST: check out the user's cart."""
    permission_classes = [IsAuthenticated]
    service_class = OrderService
    cart_service_class = CartService
    pagination_class = BasePageNumberPagination

    def get_serializer_class(self):
        if self.request.method == "POST":
            return CheckoutSerializer
        return OrderListSerializer

    def list(self, request, *args, **kwargs):
        orders = self.service_class().get_user_orders(request.user)
        page = self.paginate_queryset(orders)
        serializer = self.get_serializer(page, many=True)
        return self.get_paginated_response(serializer.data)

    def post(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        # A guest token sent at checkout is merged into the user's cart first.
        cart = self.cart_service_class().get_cart(request.user, request.headers.get(CART_TOKEN_HEADER))
        data = serializer.validated_data
        order = self.service_class().create_order(
            request.user, cart, data["note"], address=data.get("address"), save_as_default=data["save_as_default"],
        )
        return Response(OrderDetailsSerializer(order).data, status=status.HTTP_201_CREATED)


class OrderDetailsApiView(generics.RetrieveAPIView):
    permission_classes = [IsAuthenticated]
    serializer_class = OrderDetailsSerializer
    service_class = OrderService

    def get(self, request, *args, **kwargs):
        order = self.service_class().get_user_order(request.user, kwargs["uuid"])
        return Response(self.serializer_class(order).data, status=status.HTTP_200_OK)


class OrderCancelApiView(generics.GenericAPIView):
    """POST: cancel the user's order while it is pending."""
    permission_classes = [IsAuthenticated]
    serializer_class = OrderDetailsSerializer
    service_class = OrderService

    def post(self, request, *args, **kwargs):
        service = self.service_class()
        order = service.cancel_order(service.get_user_order(request.user, kwargs["uuid"]), request.user)
        return Response(self.serializer_class(order).data, status=status.HTTP_200_OK)
