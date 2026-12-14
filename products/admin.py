from django import forms
from django.contrib import admin

from inventory.constants import MANUAL_REASONS
from inventory.models import StockMovement
from inventory.services import StockService

from .models import Product, ProductImage


class ProductImageInline(admin.TabularInline):
    """The first image by sort order is the product's main image."""
    model = ProductImage
    fields = ("image", "alt_text", "sort_order")
    extra = 0


class StockMovementHistoryInline(admin.TabularInline):
    """Past stock changes, newest first. Read-only: the log is never edited."""
    model = StockMovement
    verbose_name_plural = "stock history"
    fields = ("created_at", "change", "stock_after", "reason", "order", "note", "created_by")
    readonly_fields = fields
    extra = 0
    can_delete = False
    show_change_link = False

    def has_add_permission(self, request, obj=None):
        return False


class StockChangeForm(forms.ModelForm):
    # An initial value, so an untouched blank row doesn't count as changed (and isn't validated).
    reason = forms.ChoiceField(choices=[(reason.value, reason.label) for reason in MANUAL_REASONS], initial="restock")

    class Meta:
        model = StockMovement
        fields = ("change", "reason", "note")

    def clean(self):
        data = super().clean()
        change, reason = data.get("change"), data.get("reason")
        if change is None:
            return data
        if change == 0:
            self.add_error("change", "Enter a positive or negative number of units.")
        elif reason == "restock" and change < 0:
            self.add_error("change", "A restock adds units; use an adjustment to remove them.")
        else:
            current = self.instance.product.stock if self.instance.product_id else 0
            if current + change < 0:
                self.add_error("change", f"Stock can't go below 0 (now {current}).")
        return data


class StockChangeInline(admin.TabularInline):
    """Add a restock or adjustment. Saved through StockService (see ProductAdmin.save_formset)."""
    model = StockMovement
    form = StockChangeForm
    verbose_name = verbose_name_plural = "change stock"
    extra = 1
    can_delete = False

    def get_queryset(self, request):
        return super().get_queryset(request).none()


class ProductAdmin(admin.ModelAdmin):
    list_display = ("code", "name", "is_active", "pre_order", "track_stock", "stock", "valid_from", "valid_until")
    list_filter = ("is_active", "track_stock")
    readonly_fields = ('stock', 'created_by', 'updated_by',)
    list_editable = ("name", "is_active", "pre_order",)
    inlines = (ProductImageInline, StockChangeInline, StockMovementHistoryInline)

    def save_formset(self, request, form, formset, change):
        if formset.model is not StockMovement:
            return super().save_formset(request, form, formset, change)
        # New stock changes go through the service, which locks the product and logs stock_after.
        formset.new_objects, formset.changed_objects, formset.deleted_objects = [], [], []
        for movement_form in formset.forms:
            data = getattr(movement_form, "cleaned_data", None)
            if not data or not data.get("change"):
                continue
            formset.new_objects.append(StockService().record(
                form.instance, data["change"], data["reason"], note=data.get("note", ""), user=request.user,
            ))


admin.site.register(Product, ProductAdmin)
