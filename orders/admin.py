from django.contrib import admin

from .models import Order, OrderItem


class OrderItemInline(admin.TabularInline):
    model = OrderItem
    fields = ("product_code", "product_name", "unit_price", "quantity", "line_total")
    extra = 0

    def has_add_permission(self, request, obj=None):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


class OrderAdmin(admin.ModelAdmin):
    """Staff may set any status and edit the note; everything else is read-only."""
    list_display = ("uuid", "user", "status", "total", "created_at")
    list_filter = ("status",)
    search_fields = ("uuid", "user__email")
    list_select_related = ("user",)
    fields = ("uuid", "user", "status", "note", "total", "created_at", "updated_at")
    readonly_fields = ("uuid", "user", "total", "created_at", "updated_at")
    inlines = (OrderItemInline,)

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


admin.site.register(Order, OrderAdmin)
