from django.contrib import admin

from .models import Price


class PriceAdmin(admin.ModelAdmin):
    list_display = ("code", "product", "amount", "valid_from", "valid_until", "is_active")
    list_filter = ("is_active",)
    search_fields = ("product__code", "product__name")
    list_select_related = ("product",)
    readonly_fields = ('created_by', 'updated_by', 'deactivated_at', 'replaced_by', 'planned_until', 'cut_by', 'cut_at', 'continues')


admin.site.register(Price, PriceAdmin)
