from django.urls import path

from dashboard.views import attributes, auth, brands, catalogs, customers, delivery, home, orders, products, promotions, reviews, staff, stock

app_name = "dashboard"

urlpatterns = [
    path("", home.HomeView.as_view(), name="home"),
    path("login/", auth.LoginView.as_view(), name="login"),
    path("logout/", auth.LogoutView.as_view(), name="logout"),

    path("brands/", brands.BrandListView.as_view(), name="brand-list"),
    path("brands/new/", brands.BrandCreateView.as_view(), name="brand-new"),
    path("brands/<str:code>/", brands.BrandDetailView.as_view(), name="brand-detail"),
    path("delivery/", delivery.DeliveryOptionListView.as_view(), name="delivery-list"),
    path("delivery/new/", delivery.DeliveryOptionCreateView.as_view(), name="delivery-new"),
    path("delivery/<str:code>/", delivery.DeliveryOptionDetailView.as_view(), name="delivery-detail"),

    path("staff/", staff.StaffListView.as_view(), name="staff-list"),
    path("staff/<int:pk>/remove/", staff.StaffRemoveView.as_view(), name="staff-remove"),

    path("orders/", orders.OrderListView.as_view(), name="order-list"),
    path("orders/<str:uuid>/", orders.OrderDetailView.as_view(), name="order-detail"),
    path("orders/<str:uuid>/status/<str:status>/", orders.OrderStatusView.as_view(), name="order-status"),

    path("customers/", customers.CustomerListView.as_view(), name="customer-list"),
    path("customers/<int:pk>/", customers.CustomerDetailView.as_view(), name="customer-detail"),
    path("customers/<int:pk>/block/", customers.CustomerBlockView.as_view(), name="customer-block"),

    path("reviews/", reviews.ReviewListView.as_view(), name="review-list"),
    path("reviews/<int:pk>/visibility/", reviews.ReviewVisibilityView.as_view(), name="review-visibility"),

    path("products/", products.ProductListView.as_view(), name="product-list"),
    path("products/new/", products.ProductCreateView.as_view(), name="product-new"),
    path("products/<str:code>/", products.ProductDetailView.as_view(), name="product-detail"),
    path("products/<str:code>/details/", products.ProductDetailsView.as_view(), name="product-details"),
    path("products/<str:code>/specifications/", products.ProductSpecificationsView.as_view(),
         name="product-specifications"),
    path("products/<str:code>/catalogs/", products.ProductCatalogsView.as_view(), name="product-catalogs"),
    path("products/<str:code>/options/", products.ProductOptionsView.as_view(), name="product-options"),
    path("products/<str:code>/variants/", products.ProductVariantsView.as_view(), name="product-variants"),
    path("products/<str:code>/variants/<str:variant_code>/", products.VariantUpdateView.as_view(),
         name="variant-update"),
    path("products/<str:code>/variants/<str:variant_code>/stock/", products.StockChangeView.as_view(),
         name="stock-change"),
    path("products/<str:code>/stock/", products.ProductStockView.as_view(), name="product-stock"),
    path("products/<str:code>/stock-history/", products.MovementListView.as_view(), name="movement-list"),
    path("products/<str:code>/images/", products.ImageUploadView.as_view(), name="image-upload"),
    path("products/<str:code>/images/<int:image_id>/", products.ImageUpdateView.as_view(), name="image-update"),
    path("products/<str:code>/images/<int:image_id>/move/", products.ImageMoveView.as_view(), name="image-move"),
    path("products/<str:code>/images/<int:image_id>/delete/", products.ImageDeleteView.as_view(),
         name="image-delete"),
    path("products/<str:code>/prices/", products.PriceCreateView.as_view(), name="price-create"),
    path("products/<str:code>/prices/plan/", products.PricePlanView.as_view(), name="price-plan"),
    path("products/<str:code>/prices/<int:price_id>/edit/", products.PriceUpdateView.as_view(), name="price-update"),
    path("products/<str:code>/prices/<int:price_id>/change-from/", products.PriceChangeView.as_view(),
         name="price-change-from"),
    path("products/<str:code>/prices/<int:price_id>/deactivate/", products.PriceDeactivateView.as_view(),
         name="price-deactivate"),

    path("catalogs/", catalogs.CatalogListView.as_view(), name="catalog-list"),
    path("catalogs/new/", catalogs.CatalogCreateView.as_view(), name="catalog-new"),
    path("catalogs/<str:code>/", catalogs.CatalogDetailView.as_view(), name="catalog-detail"),
    path("catalogs/<str:code>/products/", catalogs.CatalogProductsView.as_view(), name="catalog-products"),
    path("catalogs/<str:code>/products/<str:product_code>/remove/", catalogs.CatalogProductRemoveView.as_view(),
         name="catalog-product-remove"),
    path("catalogs/<str:code>/images/", catalogs.CatalogImageUploadView.as_view(), name="catalog-images"),
    path("catalogs/<str:code>/images/<int:image_id>/", catalogs.CatalogImageUpdateView.as_view(),
         name="catalog-image-update"),
    path("catalogs/<str:code>/images/<int:image_id>/move/", catalogs.CatalogImageMoveView.as_view(),
         name="catalog-image-move"),
    path("catalogs/<str:code>/images/<int:image_id>/delete/", catalogs.CatalogImageDeleteView.as_view(),
         name="catalog-image-delete"),

    path("promotions/", promotions.PromotionListView.as_view(), name="promotion-list"),
    path("promotions/new/", promotions.PromotionCreateView.as_view(), name="promotion-new"),
    path("promotions/<str:code>/", promotions.PromotionDetailView.as_view(), name="promotion-detail"),
    path("promotions/<str:code>/active/", promotions.PromotionActiveView.as_view(), name="promotion-active"),

    path("stock/", stock.StockOverviewView.as_view(), name="stock"),
    path("stock/movements/", stock.StockMovementLogView.as_view(), name="stock-movements"),
    path("stock/settings/", stock.StockSettingsView.as_view(), name="stock-settings"),
    path("stock/<str:variant_code>/change/", stock.StockOverviewChangeView.as_view(), name="stock-overview-change"),

    path("attributes/", attributes.AttributeListView.as_view(), name="attribute-list"),
    path("attributes/new/", attributes.AttributeEditView.as_view(), name="attribute-new"),
    path("attributes/<str:code>/", attributes.AttributeEditView.as_view(), name="attribute-edit"),
]
