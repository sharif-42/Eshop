from rest_framework import generics, status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from common.paginations import BasePageNumberPagination
from reviews.rest_apis.serializers import MyReviewSerializer, ReviewInputSerializer, ReviewSerializer
from reviews.services import ReviewService


class ProductReviewListApiView(generics.ListAPIView):
    """GET: a product's visible reviews, newest first. Public."""
    serializer_class = ReviewSerializer
    service_class = ReviewService
    pagination_class = BasePageNumberPagination

    def list(self, request, *args, **kwargs):
        service = self.service_class()
        reviews = service.get_visible_reviews(service.get_product(kwargs["code"]))
        page = self.paginate_queryset(reviews)
        return self.get_paginated_response(self.get_serializer(page, many=True).data)


class MyProductReviewApiView(generics.GenericAPIView):
    """PUT: create or replace the user's review of the product. DELETE: remove it (safe to repeat)."""
    permission_classes = [IsAuthenticated]
    service_class = ReviewService

    def put(self, request, *args, **kwargs):
        serializer = ReviewInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        service = self.service_class()
        review, created = service.save_review(
            request.user, service.get_product(kwargs["code"]),
            rating=data["rating"], title=data["title"].strip(), body=data["body"].strip(),
        )
        return Response(
            MyReviewSerializer(review).data, status=status.HTTP_201_CREATED if created else status.HTTP_200_OK,
        )

    def delete(self, request, *args, **kwargs):
        service = self.service_class()
        service.delete_review(request.user, service.get_product(kwargs["code"]))
        return Response(status=status.HTTP_204_NO_CONTENT)
