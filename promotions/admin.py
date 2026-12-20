from django.contrib import admin

from .models import Promotion


class PromotionAdmin(admin.ModelAdmin):
    list_display = ("title", "code", "catalog", "product", "starts_at", "ends_at", "sort_order", "is_active")
    list_filter = ("is_active",)
    search_fields = ("code", "title")
    raw_id_fields = ("product",)
    readonly_fields = ("code", "created_by", "updated_by")
    fields = ("title", "text", "button_label", "catalog", "product", "image", "image_alt",
              "starts_at", "ends_at", "sort_order", "is_active", "code", "created_by", "updated_by")


admin.site.register(Promotion, PromotionAdmin)
