from rest_framework import generics, status
from rest_framework.response import Response

from carts.exceptions import CartItemNotFoundException
from carts.rest_apis.serializers import CartSerializer, CartItemCreateSerializer, CartItemUpdateSerializer
from carts.services import CartService
from orders.services import DeliveryService

CART_TOKEN_HEADER = "X-Cart-Token"


class CartViewMixin:
    """Shared plumbing: read the guest token and render the cart."""
    service_class = CartService
    delivery_service_class = DeliveryService

    def get_cart_token(self):
        return self.request.headers.get(CART_TOKEN_HEADER)

    def cart_response(self, service, cart, status_code=status.HTTP_200_OK):
        # `total` stays the items total. The delivery charge is an estimate (the default option that
        # serves every district); checkout charges the option chosen for the address.
        summary = {**service.get_cart_summary(cart), "delivery_charge": self.delivery_service_class().get_estimated_charge()}
        data = CartSerializer(summary, context={"request": self.request}).data
        return Response(data, status=status_code)


class CartApiView(CartViewMixin, generics.GenericAPIView):
    """GET: view the cart. DELETE: remove every item."""

    def get(self, request, *args, **kwargs):
        service = self.service_class()
        cart = service.get_cart(request.user, self.get_cart_token())
        return self.cart_response(service, cart)

    def delete(self, request, *args, **kwargs):
        service = self.service_class()
        cart = service.get_cart(request.user, self.get_cart_token())
        if cart is not None:
            service.clear(cart)
        return self.cart_response(service, cart)


class CartItemListApiView(CartViewMixin, generics.GenericAPIView):
    """POST: add a product. Creates the cart (and returns its token) on a guest's first add."""
    serializer_class = CartItemCreateSerializer

    def post(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        service = self.service_class()
        # Check the product first so a failed add never leaves an empty cart behind.
        product = service.get_available_product(serializer.validated_data["product_code"])
        cart = service.get_cart(request.user, self.get_cart_token(), create=True)
        service.add_item(cart, product, serializer.validated_data["quantity"])
        return self.cart_response(service, cart, status.HTTP_201_CREATED)


class CartItemApiView(CartViewMixin, generics.GenericAPIView):
    """PATCH: set a product's quantity. DELETE: remove the product from the cart."""
    serializer_class = CartItemUpdateSerializer

    def patch(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        service = self.service_class()
        cart = self._get_existing_cart(service)
        service.update_item(cart, kwargs["product_code"], serializer.validated_data["quantity"])
        return self.cart_response(service, cart)

    def delete(self, request, *args, **kwargs):
        service = self.service_class()
        cart = self._get_existing_cart(service)
        service.remove_item(cart, kwargs["product_code"])
        return self.cart_response(service, cart)

    def _get_existing_cart(self, service):
        """A guest with no cart at all has no items to change."""
        cart = service.get_cart(self.request.user, self.get_cart_token())
        if cart is None:
            raise CartItemNotFoundException()
        return cart
