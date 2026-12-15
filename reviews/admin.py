from django import forms
from django.contrib import admin, messages
from django.contrib.admin import helpers

from reviews.models import Review
from reviews.services import ReviewService


class ReviewActionForm(helpers.ActionForm):
    reason = forms.CharField(required=False, max_length=255, label="Hide reason")


@admin.register(Review)
class ReviewAdmin(admin.ModelAdmin):
    """Staff hide or show reviews; the customer's rating and words aren't editable."""
    list_display = ("product", "user", "rating", "title", "is_hidden", "created_at")
    list_filter = ("is_hidden", "rating", "created_at")
    search_fields = ("product__code", "product__name", "user__phone_number")
    list_select_related = ("product", "user")
    readonly_fields = ("user", "product", "rating", "title", "body", "created_at", "edited_at")
    fields = readonly_fields + ("is_hidden", "hidden_reason")
    action_form = ReviewActionForm
    actions = ("hide_reviews", "show_reviews")

    def has_add_permission(self, request):
        return False

    @admin.action(description="Hide selected reviews")
    def hide_reviews(self, request, queryset):
        count = ReviewService().set_hidden(queryset, True, request.POST.get("reason", "").strip())
        self.message_user(request, f"Hid {count} review(s).", messages.SUCCESS)

    @admin.action(description="Show selected reviews")
    def show_reviews(self, request, queryset):
        count = ReviewService().set_hidden(queryset, False)
        self.message_user(request, f"Showed {count} review(s).", messages.SUCCESS)
