from django.urls import path

from reviews.rest_apis import views

app_name = 'reviews'

# Mounted under /api/v1/products/, beside the products app's own URLs.
urlpatterns = [
    path('<str:code>/reviews/', views.ProductReviewListApiView.as_view(), name='product-reviews'),
    path('<str:code>/review/', views.MyProductReviewApiView.as_view(), name='my-product-review'),
]
