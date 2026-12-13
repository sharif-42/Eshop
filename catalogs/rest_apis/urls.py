from django.urls import path
from catalogs.rest_apis import views

app_name = 'catalogs'

urlpatterns = [
    path('', views.CatalogListApiView.as_view(), name='catalog-list'),
    path('<str:code>/', views.CatalogDetailsApiView.as_view(), name='catalog-details'),
    path('<str:code>/products/', views.CatalogProductListApiView.as_view(), name='catalog-products'),
]
