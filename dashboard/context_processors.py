from django.conf import settings


def dashboard(request):
    """The shop name (sidebar, page titles) and the storefront address (links to products in the shop)."""
    return {"shop_name": settings.SHOP_NAME, "storefront_url": settings.STOREFRONT_URL}
