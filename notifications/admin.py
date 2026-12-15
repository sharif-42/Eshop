from django.contrib import admin

from notifications.models import SmsMessage


@admin.register(SmsMessage)
class SmsMessageAdmin(admin.ModelAdmin):
    """What the shop sent and what failed. Read-only: it's a log."""
    list_display = ("created_at", "kind", "phone_number", "status", "order", "error")
    list_filter = ("kind", "status", "created_at")
    search_fields = ("phone_number", "order__uuid")
    list_select_related = ("order",)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
