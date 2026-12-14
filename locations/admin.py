from django.contrib import admin

from .models import Area, District, Division


class _LocationAdmin(admin.ModelAdmin):
    """Deactivate instead of deleting: addresses and orders may point at a location."""
    search_fields = ("code", "name", "bn_name")
    readonly_fields = ("created_by", "updated_by")

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(Division)
class DivisionAdmin(_LocationAdmin):
    list_display = ("name", "bn_name", "code", "is_active")
    list_filter = ("is_active",)


@admin.register(District)
class DistrictAdmin(_LocationAdmin):
    list_display = ("name", "bn_name", "code", "division", "is_active")
    list_filter = ("is_active", "division")
    list_select_related = ("division",)


@admin.register(Area)
class AreaAdmin(_LocationAdmin):
    list_display = ("name", "bn_name", "code", "kind", "district", "is_active")
    list_filter = ("is_active", "kind", "district__division")
    list_select_related = ("district",)
    autocomplete_fields = ("district",)
