from django import forms
from django.contrib import admin, messages
from django.contrib.admin import helpers
from django.db.models import Count

from orders.constants import OrderStatus
from orders.exceptions import InvalidStatusChangeException
from orders.services import OrderService

from .models import DeliveryOption, Order, OrderItem, OrderStatusChange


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


class OrderStatusChangeInline(admin.TabularInline):
    """The order's status history, oldest first. Read-only."""
    model = OrderStatusChange
    verbose_name_plural = "status history"
    fields = ("status", "created_at", "changed_by", "note")
    readonly_fields = fields
    extra = 0
    can_delete = False

    def has_add_permission(self, request, obj=None):
        return False


class OrderActionForm(helpers.ActionForm):
    """Optional details shown next to the action menu, used by "Mark shipped" and "Cancel"."""
    courier_name = forms.CharField(required=False, max_length=64, label="Courier")
    tracking_number = forms.CharField(required=False, max_length=64, label="Tracking no.")
    reason = forms.CharField(required=False, max_length=255, label="Cancel reason")


class OrderAdmin(admin.ModelAdmin):
    """
    Status changes only through the list actions, which follow the allowed steps
    (pending → confirmed → shipped → delivered; cancel before shipping). The note, and the courier
    details while shipped, can be edited here; everything else is read-only.
    """
    list_display = ("uuid", "customer", "status", "total", "delivery_option_name", "payment_status", "created_at")
    list_filter = ("status", "payment_status", "delivery_option_code")
    search_fields = ("uuid", "user__email", "user__phone_number", "phone_number", "tracking_number")
    list_select_related = ("user",)
    readonly_fields = (
        "uuid", "user", "status", "subtotal", "delivery_charge", "total", "created_at", "updated_at",
        "cancellation_reason",
        "delivery_option_name", "delivery_option_code", "payment_method", "payment_status", "paid_at",
        "recipient_name", "phone_number", "address_line", "postcode",
        "area_name", "area_bn_name", "district_name", "district_bn_name", "division_name", "division_bn_name",
    )
    fieldsets = (
        (None, {"fields": ("uuid", "user", "status", "note", "created_at", "updated_at")}),
        ("Shipping", {"fields": ("courier_name", "tracking_number", "cancellation_reason")}),
        ("Amounts", {"fields": ("subtotal", "delivery_charge", "total")}),
        ("Delivery & payment", {"fields": (
            ("delivery_option_name", "delivery_option_code"), "payment_method", ("payment_status", "paid_at"),
        )}),
        ("Delivery address", {"fields": (
            "recipient_name", "phone_number", "address_line", "postcode",
            ("area_name", "area_bn_name"), ("district_name", "district_bn_name"), ("division_name", "division_bn_name"),
        )}),
    )
    inlines = (OrderItemInline, OrderStatusChangeInline)
    action_form = OrderActionForm
    actions = ("confirm_orders", "ship_orders", "deliver_orders", "cancel_orders")

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    def get_readonly_fields(self, request, obj=None):
        # Courier details can be corrected only while the order is shipped.
        if obj is None or obj.status != OrderStatus.SHIPPED:
            return (*self.readonly_fields, "courier_name", "tracking_number")
        return self.readonly_fields

    @admin.display(description="Customer", ordering="user")
    def customer(self, obj):
        # A guest order has no account; its recipient is who ordered.
        return obj.user if obj.user_id else f"Guest: {obj.recipient_name} {obj.phone_number}"

    @admin.action(description="Confirm selected orders")
    def confirm_orders(self, request, queryset):
        self._change_status(request, queryset, OrderStatus.CONFIRMED)

    @admin.action(description="Mark selected orders shipped")
    def ship_orders(self, request, queryset):
        tracking_number = request.POST.get("tracking_number", "").strip()
        if tracking_number and queryset.count() > 1:
            self.message_user(
                request, "A tracking number can be given for one order at a time. Nothing was changed.",
                messages.ERROR,
            )
            return
        self._change_status(
            request, queryset, OrderStatus.SHIPPED,
            courier_name=request.POST.get("courier_name", "").strip(), tracking_number=tracking_number,
        )

    @admin.action(description="Mark selected orders delivered (cash on delivery: marks them paid)")
    def deliver_orders(self, request, queryset):
        self._change_status(request, queryset, OrderStatus.DELIVERED)

    @admin.action(description="Cancel selected orders (returns their stock)")
    def cancel_orders(self, request, queryset):
        self._change_status(request, queryset, OrderStatus.CANCELLED, note=request.POST.get("reason", "").strip())

    def _change_status(self, request, queryset, status, **details):
        """Move every order that can make the step; report the rest instead of failing them all."""
        service = OrderService()
        changed, skipped = 0, []
        for order in queryset.order_by("pk"):
            try:
                service.change_status(order, status, request.user, **details)
            except InvalidStatusChangeException:
                skipped.append(f"{str(order.uuid)[:8]} ({order.get_status_display()})")
            else:
                changed += 1
        label = OrderStatus(status).label.lower()
        if changed:
            self.message_user(request, f"{changed} order(s) {label}.", messages.SUCCESS)
        if skipped:
            self.message_user(
                request, f"Skipped {len(skipped)} that can't be {label} from their status: {', '.join(skipped)}.",
                messages.WARNING,
            )


admin.site.register(Order, OrderAdmin)


@admin.register(DeliveryOption)
class DeliveryOptionAdmin(admin.ModelAdmin):
    """Deactivate instead of deleting: orders keep their own copy of the option."""
    list_display = ("name", "code", "charge", "district_list", "is_active", "sort_order")
    list_editable = ("is_active", "sort_order")
    list_filter = ("is_active",)
    search_fields = ("name", "code")
    filter_horizontal = ("districts",)
    fields = (
        "name", "code", "description", "charge", "districts", "sort_order", "is_active",
        "created_by", "created_at", "updated_by", "updated_at",
    )
    readonly_fields = ("created_by", "created_at", "updated_by", "updated_at")

    def get_queryset(self, request):
        return super().get_queryset(request).annotate(district_count=Count("districts"))

    @admin.display(description="Districts", ordering="district_count")
    def district_list(self, obj):
        return obj.district_count or "All"

    def save_model(self, request, obj, form, change):
        if obj.created_by_id is None:
            obj.created_by = request.user
        obj.updated_by = request.user
        super().save_model(request, obj, form, change)

    def has_delete_permission(self, request, obj=None):
        return False
