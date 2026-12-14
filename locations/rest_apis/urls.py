from django.urls import path

from locations.rest_apis import views

app_name = 'locations'

urlpatterns = [
    path('divisions/', views.DivisionListApiView.as_view(), name='division-list'),
    path('divisions/<str:code>/districts/', views.DistrictListApiView.as_view(), name='district-list'),
    path('districts/<str:code>/areas/', views.AreaListApiView.as_view(), name='area-list'),
]
