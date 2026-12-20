"""Eshop URL Configuration

The `urlpatterns` list routes URLs to views. For more information please see:
    https://docs.djangoproject.com/en/4.1/topics/http/urls/
Examples:
Function views
    1. Add an import:  from my_app import views
    2. Add a URL to urlpatterns:  path('', views.home, name='home')
Class-based views
    1. Add an import:  from other_app.views import Home
    2. Add a URL to urlpatterns:  path('', Home.as_view(), name='home')
Including another URLconf
    1. Import the include() function: from django.urls import include, path
    2. Add a URL to urlpatterns:  path('blog/', include('blog.urls'))
"""
from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import path, include

api_patterns = (
    [
        path("users/", include('users.rest_apis.urls')),
        path("products/", include('products.rest_apis.urls')),
        path("products/", include('reviews.rest_apis.urls')),
        path("wishlist/", include('wishlists.rest_apis.urls')),
        path("catalogs/", include('catalogs.rest_apis.urls')),
        path("promotions/", include('promotions.rest_apis.urls')),
        path("carts/", include('carts.rest_apis.urls')),
        path("orders/", include('orders.rest_apis.urls')),
        path("locations/", include('locations.rest_apis.urls')),
    ], "api"
)

urlpatterns = [
    path('admin/', admin.site.urls),
    path('dashboard/', include('dashboard.urls')),
    path("api/v1/", include(api_patterns, namespace=settings.API_VERSION_NAMESPACE)),
]

# Uploaded media; in production a web server or cloud storage serves these instead.
if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)

# silk is only installed by settings/local.py
if "silk" in settings.INSTALLED_APPS:
    urlpatterns += [
        path('silk/', include('silk.urls', namespace='silk'))
    ]
