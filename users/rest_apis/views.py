from rest_framework import generics, status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle

from users.rest_apis.serializers import (
    AddressSerializer,
    AddressWriteSerializer,
    LoginSerializer,
    RefreshTokenSerializer,
    SignupSerializer,
    UserSerializer,
)
from users.services import AddressService, AuthService


def auth_response(user, tokens):
    return {"user": UserSerializer(user).data, **tokens}


class SignupApiView(generics.GenericAPIView):
    # No authentication: a stale token in the request must not block signup or login.
    authentication_classes = []
    serializer_class = SignupSerializer
    service_class = AuthService
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "signup"

    def post(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user, tokens = self.service_class().signup(**serializer.validated_data)
        return Response(auth_response(user, tokens), status=status.HTTP_201_CREATED)


class LoginApiView(generics.GenericAPIView):
    authentication_classes = []
    serializer_class = LoginSerializer
    service_class = AuthService
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "login"

    def post(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user, tokens = self.service_class().login(
            identifier=serializer.validated_data["identifier"],
            password=serializer.validated_data["password"],
            # REMOTE_ADDR only: proxy headers can be forged until a trusted proxy is set up.
            ip_address=request.META.get("REMOTE_ADDR"),
            user_agent=request.META.get("HTTP_USER_AGENT", ""),
        )
        return Response(auth_response(user, tokens), status=status.HTTP_200_OK)


class TokenRefreshApiView(generics.GenericAPIView):
    authentication_classes = []
    serializer_class = RefreshTokenSerializer
    service_class = AuthService

    def post(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        tokens = self.service_class().refresh(serializer.validated_data["refresh"])
        return Response(tokens, status=status.HTTP_200_OK)


class LogoutApiView(generics.GenericAPIView):
    """Holding the refresh token is enough, so a user with an expired access token can still log out."""
    authentication_classes = []
    serializer_class = RefreshTokenSerializer
    service_class = AuthService

    def post(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        self.service_class().logout(serializer.validated_data["refresh"])
        return Response(status=status.HTTP_204_NO_CONTENT)


class MeApiView(generics.RetrieveAPIView):
    permission_classes = [IsAuthenticated]
    serializer_class = UserSerializer

    def get(self, request, *args, **kwargs):
        return Response(self.serializer_class(request.user).data, status=status.HTTP_200_OK)


class MeAddressApiView(generics.GenericAPIView):
    """GET, PUT (create or replace) and DELETE the user's saved delivery address."""
    permission_classes = [IsAuthenticated]
    service_class = AddressService

    def get_serializer_class(self):
        if self.request.method == "PUT":
            return AddressWriteSerializer
        return AddressSerializer

    def get(self, request, *args, **kwargs):
        address = self.service_class().get_address(request.user)
        return Response(AddressSerializer(address).data, status=status.HTTP_200_OK)

    def put(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        address = self.service_class().save_address(request.user, serializer.validated_data)
        return Response(AddressSerializer(address).data, status=status.HTTP_200_OK)

    def delete(self, request, *args, **kwargs):
        self.service_class().delete_address(request.user)
        return Response(status=status.HTTP_204_NO_CONTENT)
