from django.urls import path

from carts.rest_apis import views

app_name = 'carts'

urlpatterns = [
    path('', views.CartApiView.as_view(), name='cart-details'),
    path('items/', views.CartItemListApiView.as_view(), name='cart-items'),
    path('items/<str:variant_code>/', views.CartItemApiView.as_view(), name='cart-item'),
]
