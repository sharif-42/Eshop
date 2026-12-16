from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin

from .forms import UserChangeForm, UserCreationForm
from .models import Address, User, UserLoginLog


class AddressInline(admin.StackedInline):
    model = Address
    autocomplete_fields = ("area",)
    extra = 0


class UserAdmin(BaseUserAdmin):
    form = UserChangeForm
    add_form = UserCreationForm
    ordering = ["-id"]
    list_display = ('phone_number', 'email', 'first_name', 'last_name', 'is_staff', 'is_blocked', 'is_active')
    list_filter = ('is_active', 'is_staff', 'is_blocked')
    search_fields = ('phone_number', 'email', 'first_name', 'last_name')
    readonly_fields = ('joined_date', 'last_login', 'updated_at')
    inlines = (AddressInline,)

    fieldsets = (
        (None, {'fields': ('phone_number', 'email', 'password')}),
        ('Personal info', {'fields': ('first_name', 'last_name')}),
        ('Status', {'fields': ('is_active', 'is_blocked', 'is_staff', 'is_superuser')}),
        ('Permissions', {'fields': ('groups', 'user_permissions')}),
        ('Important dates', {'fields': ('last_login', 'updated_at', 'joined_date')}),
    )
    def get_inlines(self, request, obj):
        # The add form is the short password form; the address is added once the user exists.
        return self.inlines if obj else ()

    add_fieldsets = (
        (None, {
            'classes': ('wide',),
            'fields': ('phone_number', 'email', 'usable_password', 'password1', 'password2'),
        }),
        ('Personal info', {'fields': ('first_name', 'last_name')}),
    )


class UserLoginLogModelAdmin(admin.ModelAdmin):
    """Read-only audit trail of API and dashboard login attempts."""
    list_display = ("identifier", "user", "source", "is_successful", "ip_address", "attempted_time")
    list_filter = ("is_successful", "source")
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
