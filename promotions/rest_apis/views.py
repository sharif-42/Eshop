from rest_framework import generics
from rest_framework.permissions import AllowAny
from rest_framework.response import Response

from promotions.rest_apis.serializers import PromotionSerializer
from promotions.services import PromotionService


class CurrentPromotionApiView(generics.GenericAPIView):
    """The promotion the home page shows now: ``{"promotion": {...}}``, or ``{"promotion": null}`` when none."""

    serializer_class = PromotionSerializer
    service_class = PromotionService
    permission_classes = [AllowAny]

    def get(self, request, *args, **kwargs):
        promotion = self.service_class().current()
        data = self.get_serializer(promotion).data if promotion else None
        return Response({"promotion": data})
