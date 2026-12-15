from django.urls import path

from wishlists.rest_apis import views

app_name = 'wishlists'

urlpatterns = [
    path('', views.WishlistApiView.as_view(), name='wishlist'),
    path('<str:product_code>/', views.WishlistItemApiView.as_view(), name='wishlist-item'),
]
