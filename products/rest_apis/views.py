from rest_framework import status, generics
from rest_framework.response import Response

from products.services import ProductService, VariantService
from products.rest_apis.serializers import (
    ProductListQuerySerializer,
    ProductListItemSerializer,
    ProductDetailsSerializer,
    ProductFiltersSerializer,
)
from common.paginations import BasePageNumberPagination
from prices.services import PriceService
from catalogs.services import CatalogService
from inventory.services import StockService
from reviews.services import ReviewService
from wishlists.services import WishlistService


class ProductListApiView(generics.ListAPIView):
    serializer_class = ProductListItemSerializer
    service_class = ProductService
    pagination_class = BasePageNumberPagination

    def list(self, request, *args, **kwargs):
        query = ProductListQuerySerializer(data=request.query_params)
        query.is_valid(raise_exception=True)
        product_list = self.service_class().get_active_product_list(user=request.user, **query.to_service_kwargs())

        page = self.paginate_queryset(product_list)
        if page is not None:
            serializer = self.get_serializer(page, many=True)
            return self.get_paginated_response(serializer.data)

        serializer = self.get_serializer(product_list, many=True)
        return Response(serializer.data, status=status.HTTP_200_OK)


class ProductFiltersApiView(generics.GenericAPIView):
    """The product list's filter values (attributes with counts, price range) for the same query params."""
    serializer_class = ProductFiltersSerializer
    service_class = ProductService

    def get(self, request, *args, **kwargs):
        query = ProductListQuerySerializer(data=request.query_params)
        query.is_valid(raise_exception=True)
        params = query.to_service_kwargs()
        params.pop("ordering")
        filters = self.service_class().get_filter_options(**params)
        return Response(self.get_serializer(filters).data, status=status.HTTP_200_OK)


class ProductDetailsApiView(generics.RetrieveAPIView):
    serializer_class = ProductDetailsSerializer
    service_class = ProductService
    price_service_class = PriceService
    catalog_service_class = CatalogService
    stock_service_class = StockService
    review_service_class = ReviewService
    wishlist_service_class = WishlistService
    variant_service_class = VariantService

    def get(self, request, *args, **kwargs):
        product = self.service_class().get_product_by_code(code=kwargs.get('code'), use_cache=True)
        # Images, price, catalogs, brand, variants, stock, ratings and the wishlist/review state are read fresh here, not from the cached product, so changes show at once.
        self.stock_service_class().refresh(product)
        variants = self.variant_service_class()
        context = {
            **self.get_serializer_context(),
            "price": self.price_service_class().get_product_price(product),
            "catalogs": self.catalog_service_class().get_product_catalogs(product),
            "brand": self.service_class.get_shop_brand(product),
            "options": variants.get_options(product),
            "variants": variants.get_active_variants(product),
            **self._personal_context(request.user, product),
        }
        response = self.get_serializer(product, context=context).data
        return Response(response, status=status.HTTP_200_OK)

    def _personal_context(self, user, product):
        """Ratings and the user's own wishlist/review state, read fresh (not from the cached product)."""
        reviews = self.review_service_class()
        return {
            "rating": reviews.get_rating_summary(product),
            "in_wishlist": self.wishlist_service_class().is_saved(user, product),
            "my_review": reviews.get_user_review(user, product),
            "can_review": reviews.can_review(user, product),
        }
