from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin

from .forms import UserChangeForm, UserCreationForm
from .models import User, UserLoginLog


class UserAdmin(BaseUserAdmin):
    form = UserChangeForm
    add_form = UserCreationForm
    ordering = ["-id"]
    list_display = ('phone_number', 'email', 'first_name', 'last_name', 'is_staff', 'is_blocked', 'is_active')
    list_filter = ('is_active', 'is_staff', 'is_blocked')
    search_fields = ('phone_number', 'email', 'first_name', 'last_name')
    readonly_fields = ('joined_date', 'last_login', 'updated_at')

    fieldsets = (
        (None, {'fields': ('phone_number', 'email', 'password')}),
        ('Personal info', {'fields': ('first_name', 'last_name')}),
        ('Status', {'fields': ('is_active', 'is_blocked', 'is_staff', 'is_superuser')}),
        ('Permissions', {'fields': ('groups', 'user_permissions')}),
        ('Important dates', {'fields': ('last_login', 'updated_at', 'joined_date')}),
    )
    add_fieldsets = (
        (None, {
            'classes': ('wide',),
            'fields': ('phone_number', 'email', 'usable_password', 'password1', 'password2'),
        }),
        ('Personal info', {'fields': ('first_name', 'last_name')}),
    )


class UserLoginLogModelAdmin(admin.ModelAdmin):
    """Read-only audit trail of API login attempts."""
    list_display = ("identifier", "user", "is_successful", "ip_address", "attempted_time")
    list_filter = ("is_successful",)
    search_fields = ("identifier",)
    list_select_related = ("user",)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


admin.site.register(UserLoginLog, UserLoginLogModelAdmin)
admin.site.register(User, UserAdmin)
