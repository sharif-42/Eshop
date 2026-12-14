from django.contrib import admin

from .models import StockSettings


@admin.register(StockSettings)
class StockSettingsAdmin(admin.ModelAdmin):
    """One row: edit it, never add or delete."""
    fields = ("low_stock_threshold", "created_by", "created_at", "updated_by", "updated_at")
    readonly_fields = ("created_by", "created_at", "updated_by", "updated_at")

    def has_add_permission(self, request):
        return not StockSettings.objects.exists()

    def has_delete_permission(self, request, obj=None):
        return False

    def save_model(self, request, obj, form, change):
        if obj.created_by_id is None:
            obj.created_by = request.user
        obj.updated_by = request.user
        super().save_model(request, obj, form, change)
