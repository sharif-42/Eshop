from rest_framework import generics, status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response

from carts.rest_apis.views import CART_TOKEN_HEADER
from carts.services import CartService
from common.client_ip import ClientIpScopedRateThrottle
from common.paginations import BasePageNumberPagination
from orders.rest_apis.serializers import (
    CheckoutSerializer,
    DeliveryOptionSerializer,
    GuestCheckoutSerializer,
    OrderDetailsSerializer,
    OrderListSerializer,
)
from orders.services import DeliveryService, OrderService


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
            delivery_option=data.get("delivery_option"), payment_method=data["payment_method"],
        )
        return Response(OrderDetailsSerializer(order).data, status=status.HTTP_201_CREATED)


class DeliveryOptionListApiView(generics.ListAPIView):
    """GET ?area=<code>: the delivery options for an address in that area, default first. Public, unpaginated."""
    permission_classes = [AllowAny]
    serializer_class = DeliveryOptionSerializer
    service_class = DeliveryService
    pagination_class = None

    def list(self, request, *args, **kwargs):
        options = list(self.service_class().get_options_for_area(request.query_params.get("area")))
        context = {"default_pk": options[0].pk if options else None}
        return Response(self.serializer_class(options, many=True, context=context).data)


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


class GuestCheckoutApiView(generics.GenericAPIView):
    """
    POST: check out the guest cart named by the X-Cart-Token header, without an account. The order
    has no user, even if the request is logged in; its UUID is the guest's key to it.
    """
    # No authentication: guest orders ignore any login, and a stale token must not block them.
    authentication_classes = []
    permission_classes = [AllowAny]
    serializer_class = GuestCheckoutSerializer
    service_class = OrderService
    cart_service_class = CartService
    throttle_classes = [ClientIpScopedRateThrottle]
    throttle_scope = "guest_checkout"

    def post(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        # No token, an unknown or expired one: no cart, which checkout refuses as CART_EMPTY.
        cart = self.cart_service_class().find_guest_cart(request.headers.get(CART_TOKEN_HEADER))
        data = serializer.validated_data
        order = self.service_class().create_order(
            None, cart, data["note"], address=data["address"],
            delivery_option=data.get("delivery_option"), payment_method=data["payment_method"],
        )
        return Response(OrderDetailsSerializer(order).data, status=status.HTTP_201_CREATED)


class GuestOrderDetailsApiView(generics.RetrieveAPIView):
    """GET: a guest order by its UUID. An account's order is not found here."""
    authentication_classes = []
    permission_classes = [AllowAny]
    serializer_class = OrderDetailsSerializer
    service_class = OrderService

    def get(self, request, *args, **kwargs):
        order = self.service_class().get_guest_order(kwargs["uuid"])
        return Response(self.serializer_class(order).data, status=status.HTTP_200_OK)


class GuestOrderCancelApiView(generics.GenericAPIView):
    """POST: cancel a guest order while it is pending."""
    authentication_classes = []
    permission_classes = [AllowAny]
    serializer_class = OrderDetailsSerializer
    service_class = OrderService
    throttle_classes = [ClientIpScopedRateThrottle]
    throttle_scope = "guest_cancel"

    def post(self, request, *args, **kwargs):
        service = self.service_class()
        order = service.cancel_order(service.get_guest_order(kwargs["uuid"]))
        return Response(self.serializer_class(order).data, status=status.HTTP_200_OK)
