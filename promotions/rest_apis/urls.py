from django.urls import path

from promotions.rest_apis import views

app_name = 'promotions'

urlpatterns = [
    path('current/', views.CurrentPromotionApiView.as_view(), name='promotion-current'),
]
