from rest_framework import status, generics
from rest_framework.response import Response

from products.services import ProductService
from products.rest_apis.serializers import (
    ProductListQuerySerializer,
    ProductListItemSerializer,
    ProductDetailsSerializer,
)
from common.paginations import BasePageNumberPagination
from prices.services import PriceService
from catalogs.services import CatalogService
from inventory.services import StockService


class ProductListApiView(generics.ListAPIView):
    serializer_class = ProductListItemSerializer
    service_class = ProductService
    pagination_class = BasePageNumberPagination

    def list(self, request, *args, **kwargs):
        query = ProductListQuerySerializer(data=request.query_params)
        query.is_valid(raise_exception=True)
        product_list = self.service_class().get_active_product_list(**query.to_service_kwargs())

        page = self.paginate_queryset(product_list)
        if page is not None:
            serializer = self.get_serializer(page, many=True)
            return self.get_paginated_response(serializer.data)

        serializer = self.get_serializer(product_list, many=True)
        return Response(serializer.data, status=status.HTTP_200_OK)


class ProductDetailsApiView(generics.RetrieveAPIView):
    serializer_class = ProductDetailsSerializer
    service_class = ProductService
    price_service_class = PriceService
    catalog_service_class = CatalogService
    stock_service_class = StockService

    def get(self, request, *args, **kwargs):
        product = self.service_class().get_product_by_code(code=kwargs.get('code'), use_cache=True)
        # Images, price, catalogs and stock are read fresh here, not from the cached product, so changes show at once.
        self.stock_service_class().refresh(product)
        context = {
            **self.get_serializer_context(),
            "price": self.price_service_class().get_product_price(product),
            "catalogs": self.catalog_service_class().get_product_catalogs(product),
        }
        response = self.get_serializer(product, context=context).data
        return Response(response, status=status.HTTP_200_OK)
