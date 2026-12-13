from rest_framework import status, generics
from rest_framework.response import Response

from catalogs.services import CatalogService
from catalogs.rest_apis.serializers import CatalogSerializer, CatalogProductSerializer
from common.paginations import BasePageNumberPagination
from prices.services import PriceService


class CatalogListApiView(generics.ListAPIView):
    serializer_class = CatalogSerializer
    service_class = CatalogService
    pagination_class = BasePageNumberPagination

    def list(self, request, *args, **kwargs):
        catalog_list = self.service_class().get_active_catalog_list()

        page = self.paginate_queryset(catalog_list)
        serializer = self.get_serializer(page, many=True)
        return self.get_paginated_response(serializer.data)


class CatalogDetailsApiView(generics.RetrieveAPIView):
    serializer_class = CatalogSerializer
    service_class = CatalogService

    def get(self, request, *args, **kwargs):
        catalog = self.service_class().get_catalog_by_code(code=kwargs.get('code'))
        response = self.serializer_class(catalog).data
        return Response(response, status=status.HTTP_200_OK)


class CatalogProductListApiView(generics.ListAPIView):
    serializer_class = CatalogProductSerializer
    service_class = CatalogService
    price_service_class = PriceService
    pagination_class = BasePageNumberPagination

    def list(self, request, *args, **kwargs):
        service = self.service_class()
        catalog = service.get_catalog_by_code(code=kwargs.get('code'))
        product_list = service.get_catalog_products(catalog)

        page = self.paginate_queryset(product_list)
        prices = self.price_service_class().get_product_prices(page)
        serializer = self.get_serializer(page, many=True, context={**self.get_serializer_context(), "prices": prices})
        return self.get_paginated_response(serializer.data)
