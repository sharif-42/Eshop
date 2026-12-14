from django.contrib import admin

from inventory.services import StockService
from orders.constants import OrderStatus

from .models import DeliverySettings, Order, OrderItem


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
    search_fields = ("uuid", "user__email", "user__phone_number", "phone_number")
    list_select_related = ("user",)
    readonly_fields = (
        "uuid", "user", "subtotal", "delivery_charge", "total", "created_at", "updated_at",
        "recipient_name", "phone_number", "address_line", "postcode",
        "area_name", "area_bn_name", "district_name", "district_bn_name", "division_name", "division_bn_name",
    )
    fieldsets = (
        (None, {"fields": ("uuid", "user", "status", "note", "created_at", "updated_at")}),
        ("Amounts", {"fields": ("subtotal", "delivery_charge", "total")}),
        ("Delivery address", {"fields": (
            "recipient_name", "phone_number", "address_line", "postcode",
            ("area_name", "area_bn_name"), ("district_name", "district_bn_name"), ("division_name", "division_bn_name"),
        )}),
    )
    inlines = (OrderItemInline,)

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    def get_readonly_fields(self, request, obj=None):
        # Cancelled is final: its stock has been returned.
        if obj is not None and obj.status == OrderStatus.CANCELLED:
            return (*self.readonly_fields, "status")
        return self.readonly_fields

    def save_model(self, request, obj, form, change):
        super().save_model(request, obj, form, change)
        if "status" in form.changed_data and obj.status == OrderStatus.CANCELLED:
            StockService().return_for_order(obj)


admin.site.register(Order, OrderAdmin)


@admin.register(DeliverySettings)
class DeliverySettingsAdmin(admin.ModelAdmin):
    """One row: edit it, never add or delete."""
    fields = ("charge", "created_by", "created_at", "updated_by", "updated_at")
    readonly_fields = ("created_by", "created_at", "updated_by", "updated_at")

    def save_model(self, request, obj, form, change):
        if obj.created_by_id is None:
            obj.created_by = request.user
        obj.updated_by = request.user
        super().save_model(request, obj, form, change)

    def has_add_permission(self, request):
        return not DeliverySettings.objects.exists()

    def has_delete_permission(self, request, obj=None):
        return False
