from django.urls import path
from products.rest_apis import views

app_name = 'products'

urlpatterns = [
    path('', views.ProductListApiView.as_view(), name='product-list'),
    # Before the detail route, which would take "filters" as a product code.
    path('filters/', views.ProductFiltersApiView.as_view(), name='product-filters'),
    path('<str:code>/', views.ProductDetailsApiView.as_view(), name='product-details'),
]