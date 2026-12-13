from django.contrib import admin
from django.db.models import Count

from .models import Cart, CartItem


class CartItemInline(admin.TabularInline):
    model = CartItem
    fields = ("product", "quantity", "created_at")
    extra = 0

    def has_add_permission(self, request, obj=None):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


class CartOwnerFilter(admin.SimpleListFilter):
    title = "owner"
    parameter_name = "owner"

    def lookups(self, request, model_admin):
        return (("guest", "Guest"), ("user", "User"))

    def queryset(self, request, queryset):
        if self.value() == "guest":
            return queryset.filter(user__isnull=True)
        if self.value() == "user":
            return queryset.filter(user__isnull=False)
        return queryset


class CartAdmin(admin.ModelAdmin):
    """Read-only: carts are for support and debugging, not editing."""
    list_display = ("id", "user", "token", "item_count", "updated_at")
    list_filter = (CartOwnerFilter,)
    search_fields = ("user__email", "token")
    list_select_related = ("user",)
    inlines = (CartItemInline,)

    def get_queryset(self, request):
        return super().get_queryset(request).annotate(_item_count=Count("items"))

    @admin.display(ordering="_item_count", description="items")
    def item_count(self, obj):
        return obj._item_count

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


admin.site.register(Cart, CartAdmin)
