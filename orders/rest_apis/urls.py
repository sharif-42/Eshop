from django.urls import path

from orders.rest_apis import views

app_name = 'orders'

urlpatterns = [
    path('', views.OrderListApiView.as_view(), name='order-list'),
    path('delivery-options/', views.DeliveryOptionListApiView.as_view(), name='delivery-option-list'),
    # <str:uuid> so a malformed value reaches the service and gets ORDER_NOT_FOUND.
    path('<str:uuid>/', views.OrderDetailsApiView.as_view(), name='order-details'),
    path('<str:uuid>/cancel/', views.OrderCancelApiView.as_view(), name='order-cancel'),
]
