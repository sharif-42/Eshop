from rest_framework import generics

from catalogs.services import CatalogService
from catalogs.rest_apis.serializers import CatalogSerializer
from common.paginations import BasePageNumberPagination


class CatalogListApiView(generics.ListAPIView):
    serializer_class = CatalogSerializer
    service_class = CatalogService
    pagination_class = BasePageNumberPagination

    def list(self, request, *args, **kwargs):
        catalog_list = self.service_class().get_active_catalog_list(with_images=True)

        page = self.paginate_queryset(catalog_list)
        serializer = self.get_serializer(page, many=True)
        return self.get_paginated_response(serializer.data)
