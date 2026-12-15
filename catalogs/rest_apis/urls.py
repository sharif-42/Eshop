from django.urls import path
from catalogs.rest_apis import views

app_name = 'catalogs'

urlpatterns = [
    path('', views.CatalogListApiView.as_view(), name='catalog-list'),
]
