from django.contrib import admin

from .models import Product, ProductImage


class ProductImageInline(admin.TabularInline):
    """The first image by sort order is the product's main image."""
    model = ProductImage
    fields = ("image", "alt_text", "sort_order")
    extra = 0


class ProductAdmin(admin.ModelAdmin):
    list_display = ("code", "name", "is_active", "pre_order", "valid_from", "valid_until")
    list_filter = ("is_active",)
    readonly_fields = ('created_by', 'updated_by',)
    list_editable = ("name", "is_active", "pre_order",)
    inlines = (ProductImageInline,)


admin.site.register(Product, ProductAdmin)
