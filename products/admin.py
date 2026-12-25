from django import forms
from django.contrib import admin, messages
from django.forms.models import BaseInlineFormSet

from inventory.constants import MANUAL_REASONS
from inventory.models import StockMovement
from inventory.services import StockService
from products.services import AttributeService, ProductEditService
from .models import (
    MAX_OPTIONS,
    Attribute,
    AttributeValue,
    Brand,
    Product,
    ProductAttribute,
    ProductImage,
    ProductSpecification,
    ProductVariant,
)


def edited_product_id(request):
    """The pk of the product whose change page is being shown or saved; None on the add page."""
    match = request.resolver_match
    return match.kwargs.get("object_id") if match else None


# --- shop-wide attributes ------------------------------------------------------------------

class AttributeValueFormSet(BaseInlineFormSet):
    def clean(self):
        super().clean()
        for form in self.deleted_forms:
            value = form.instance
            if value.pk and AttributeService.is_in_use(value):
                raise forms.ValidationError(
                    f'"{value.value}" is used by products. Remove it from those products first.')


class BlankCodeForm(forms.ModelForm):
    """
    Codes are lower-cased here, so "XL" next to an existing "xl" fails as a duplicate on the form. A
    blank code is left for the model's save to fill from the name (None also keeps two new blank
    rows from clashing).
    """

    def clean_code(self):
        return (self.cleaned_data.get("code") or "").lower() or None


class AttributeValueInline(admin.TabularInline):
    model = AttributeValue
    form = BlankCodeForm
    formset = AttributeValueFormSet
    fields = ("value", "code", "swatch", "sort_order")
    prepopulated_fields = {"code": ("value",)}
    extra = 1


@admin.register(Attribute)
class AttributeAdmin(admin.ModelAdmin):
    """Size, Colour, Storage...: defined once, used by many products. Can't be deleted while a product uses it."""
    form = BlankCodeForm
    list_display = ("name", "code", "value_list", "sort_order")
    list_editable = ("sort_order",)
    fields = ("name", "code", "sort_order")
    prepopulated_fields = {"code": ("name",)}
    inlines = (AttributeValueInline,)

    def get_queryset(self, request):
        return super().get_queryset(request).prefetch_related("values")

    @admin.display(description="values")
    def value_list(self, obj):
        return ", ".join(value.value for value in obj.values.all())


@admin.register(Brand)
class BrandAdmin(admin.ModelAdmin):
    """Who makes the products. Can't be deleted while a product has it; turn it off instead."""
    list_display = ("name", "code", "is_active")
    list_editable = ("is_active",)
    search_fields = ("name", "code")
    fields = ("name", "code", "is_active")
    prepopulated_fields = {"code": ("name",)}

    def save_model(self, request, obj, form, change):
        if not change:
            obj.created_by = request.user
        obj.updated_by = request.user
        super().save_model(request, obj, form, change)


# --- attributes and variants of a product ----------------------------------------------------

class ProductAttributeForm(forms.ModelForm):
    class Meta:
        model = ProductAttribute
        fields = ("attribute", "values")

    def clean(self):
        data = super().clean()
        attribute, values = data.get("attribute"), data.get("values")
        if attribute and values is not None:
            wrong = [value.value for value in values if value.attribute_id != attribute.pk]
            if wrong:
                self.add_error("values", f"Not values of {attribute.name}: {', '.join(wrong)}.")
        return data


class ProductAttributeFormSet(BaseInlineFormSet):
    def clean(self):
        super().clean()
        kept = [form.cleaned_data for form in self.forms
                if getattr(form, "cleaned_data", None) and not form.cleaned_data.get("DELETE")]
        picks = [(data["attribute"], list(data.get("values") or [])) for data in kept if data.get("attribute")]
        ProductEditService.validate_options(picks)


class ProductAttributeInline(admin.TabularInline):
    """
    The attributes the product uses and the values it is sold in. Saving creates a variant for
    every new combination (stock 0).
    """
    model = ProductAttribute
    form = ProductAttributeForm
    formset = ProductAttributeFormSet
    filter_horizontal = ("values",)
    extra = 0
    max_num = MAX_OPTIONS
    verbose_name = "attribute"
    verbose_name_plural = "attributes (size, colour, ...)"

    def formfield_for_manytomany(self, db_field, request, **kwargs):
        if db_field.name == "values":
            kwargs["queryset"] = AttributeValue.objects.select_related("attribute")
        return super().formfield_for_manytomany(db_field, request, **kwargs)


class ProductVariantInline(admin.TabularInline):
    """
    Created from the attributes; staff deactivate the combinations they don't sell. Stock changes
    through "change stock" below.
    """
    model = ProductVariant
    fields = ("code", "name", "stock", "is_active", "sort_order")
    readonly_fields = ("name", "stock")
    extra = 0
    can_delete = False

    def has_add_permission(self, request, obj=None):
        return False


class ProductImageInline(admin.TabularInline):
    """The first image by sort order is the product's main image."""
    model = ProductImage
    fields = ("image", "alt_text", "attribute_value", "sort_order")
    extra = 0

    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        if db_field.name == "attribute_value":
            kwargs["queryset"] = AttributeValue.objects.filter(
                product_attributes__product_id=edited_product_id(request)).select_related("attribute")
        return super().formfield_for_foreignkey(db_field, request, **kwargs)


class ProductSpecificationInline(admin.TabularInline):
    """The spec sheet: rows in sort order, grouped under their heading in the shop."""
    model = ProductSpecification
    fields = ("group", "name", "value", "sort_order")
    extra = 0


# --- stock ---------------------------------------------------------------------------------

class StockMovementHistoryInline(admin.TabularInline):
    """Past stock changes, newest first. Read-only: the log is never edited."""
    model = StockMovement
    verbose_name_plural = "stock history"
    fields = ("created_at", "variant", "change", "stock_after", "reason", "order", "note", "created_by")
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
        fields = ("variant", "change", "reason", "note")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["variant"].required = False  # checked in clean, only when a change is entered

    def clean(self):
        data = super().clean()
        change, reason, variant = data.get("change"), data.get("reason"), data.get("variant")
        if change is None:
            return data
        if variant is None:
            self.add_error("variant", "Choose the variant whose stock changes.")
            return data
        error = StockService.manual_change_error(variant, change, reason)
        if error:
            self.add_error("change", error)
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

    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        if db_field.name == "variant":
            variants = ProductVariant.objects.filter(product_id=edited_product_id(request), is_active=True)
            kwargs["queryset"] = variants
            if variants.count() == 1:
                kwargs["initial"] = variants.first()
        return super().formfield_for_foreignkey(db_field, request, **kwargs)


# --- product -------------------------------------------------------------------------------

class ProductAdmin(admin.ModelAdmin):
    list_display = ("code", "name", "brand", "default_price", "purchase_price", "is_active", "pre_order", "track_stock",
                    "valid_from", "valid_until")
    list_filter = ("is_active", "track_stock", "brand")
    list_select_related = ("brand",)
    readonly_fields = ('created_by', 'updated_by',)
    list_editable = ("name", "is_active", "pre_order",)
    inlines = (ProductAttributeInline, ProductVariantInline, StockChangeInline, ProductImageInline,
               ProductSpecificationInline, StockMovementHistoryInline)

    def save_formset(self, request, form, formset, change):
        if formset.model is ProductVariant:
            # Turning a variant on or off here is the staff's choice, which the sync then keeps.
            for variant_form in formset.forms:
                if "is_active" in variant_form.changed_data:
                    variant_form.instance.off_by_staff = not variant_form.instance.is_active
            return super().save_formset(request, form, formset, change)
        if formset.model is not StockMovement:
            return super().save_formset(request, form, formset, change)
        # New stock changes go through the service, which locks the variant and logs stock_after.
        formset.new_objects, formset.changed_objects, formset.deleted_objects = [], [], []
        for movement_form in formset.forms:
            data = getattr(movement_form, "cleaned_data", None)
            if not data or not data.get("change"):
                continue
            formset.new_objects.append(StockService().record(
                data["variant"], data["change"], data["reason"], note=data.get("note", ""), user=request.user,
            ))

    def save_related(self, request, form, formsets, change):
        super().save_related(request, form, formsets, change)
        product = form.instance
        created = ProductEditService().sync_variants(product)
        if created:
            self.message_user(request, f"Created {len(created)} variant(s) with stock 0. "
                                       "Deactivate the ones you don't sell.", messages.SUCCESS)
        for variant in ProductEditService.inactive_variants_with_stock(product):
            self.message_user(
                request, f"Inactive variant {variant.code} still has {variant.stock} in stock; "
                         "adjust it to 0 or move the units to an active variant.", messages.WARNING)


admin.site.register(Product, ProductAdmin)
