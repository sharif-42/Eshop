from django.contrib import admin

from .models import Catalog, CatalogProduct


class CatalogProductInline(admin.TabularInline):
    model = CatalogProduct
    fields = ("product", "sort_order")
    extra = 0


class CatalogAdmin(admin.ModelAdmin):
    list_display = ("code", "name", "sort_order", "is_active")
    list_filter = ("is_active",)
    search_fields = ("code", "name")
    readonly_fields = ('created_by', 'updated_by',)
    inlines = (CatalogProductInline,)


admin.site.register(Catalog, CatalogAdmin)
