from decimal import Decimal

from django import forms
from django.core.exceptions import ValidationError
from django.core.validators import RegexValidator
from django.forms import BaseInlineFormSet, inlineformset_factory

from inventory.constants import MANUAL_REASONS
from inventory.services import StockService
from catalogs.models import Catalog
from locations.models import District
from orders.models import DeliveryOption
from products.models import Attribute, AttributeValue, Product, ProductVariant
from products.services import AttributeService, ProductEditService

DATETIME_WIDGET = forms.DateTimeInput(attrs={"type": "datetime-local"}, format="%Y-%m-%dT%H:%M")

# Product codes end up in shop and dashboard URLs; these paths are taken by other pages.
RESERVED_CODES = {"filters", "new"}
code_characters = RegexValidator(r"^[A-Za-z0-9_-]+$", "Use letters, digits, - and _ only.")


class LoginForm(forms.Form):
    identifier = forms.CharField(label="Phone or email", max_length=255,
                                 widget=forms.TextInput(attrs={"autocomplete": "username", "autofocus": True}))
    password = forms.CharField(widget=forms.PasswordInput(attrs={"autocomplete": "current-password"}))


class StaffAddForm(forms.Form):
    identifier = forms.CharField(label="Phone or email of an existing account", max_length=255,
                                 help_text="They sign up in the shop first. Nobody types their password here.")


# --- products --------------------------------------------------------------------------------

class ProductForm(forms.ModelForm):
    """Create and edit a product. The code can only be set when creating."""

    catalogs = forms.ModelMultipleChoiceField(queryset=None, required=False, widget=forms.CheckboxSelectMultiple)

    class Meta:
        model = Product
        fields = ("code", "name", "short_description", "long_description", "default_price",
                  "valid_from", "valid_until", "track_stock", "pre_order", "is_active")
        labels = {
            "default_price": "Price",
            "pre_order": "Pre-order",
            "is_active": "Active",
        }
        help_texts = {
            "name": "",
            "code": "Used in shop links and variant codes. Can't be changed later.",
            "long_description": "Shown on the product page.",
            "default_price": "Used whenever no price window covers the time.",
            "valid_from": "The product shows in the shop from this time.",
            "valid_until": "And leaves the shop after this time.",
            "short_description": "One or two lines, shown in lists.",
            "track_stock": "Off: unlimited, never out of stock (e.g. a service).",
            "pre_order": "Can be ordered when out of stock.",
            "is_active": "Off hides the product everywhere.",
        }
        widgets = {
            "valid_from": DATETIME_WIDGET,
            "valid_until": DATETIME_WIDGET,
            "short_description": forms.Textarea(attrs={"rows": 2}),
            "long_description": forms.Textarea(attrs={"rows": 6}),
            "default_price": forms.NumberInput(attrs={"step": "0.01", "min": "0"}),
        }

    def __init__(self, *args, catalogs, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["catalogs"].queryset = catalogs
        self.fields["catalogs"].label_from_instance = lambda catalog: catalog.name
        self.fields["code"].validators.append(code_characters)
        self.fields["valid_from"].required = True
        self.fields["valid_until"].required = True
        if self.instance.pk:
            self.fields["code"].disabled = True

    def clean_code(self):
        code = self.cleaned_data["code"]
        if self.instance.pk:
            return self.instance.code
        if code.lower() in RESERVED_CODES:
            raise ValidationError(f'"{code}" is reserved; choose another code.')
        if Product.objects.filter(code=code).exists() or ProductVariant.objects.filter(code=code).exists():
            raise ValidationError("A product or variant already uses this code.")
        return code

    def clean(self):
        data = super().clean()
        valid_from, valid_until = data.get("valid_from"), data.get("valid_until")
        if valid_from and valid_until and valid_until <= valid_from:
            self.add_error("valid_until", "Must be later than the start.")
        return data

    def product_data(self) -> dict:
        """The model fields of the cleaned form (without catalogs)."""
        return {name: value for name, value in self.cleaned_data.items() if name != "catalogs"}


class OptionsForm(forms.Form):
    """One field per shop attribute: the values the product is sold in. Attributes with none ticked aren't used."""

    def __init__(self, *args, attributes, **kwargs):
        super().__init__(*args, **kwargs)
        self.attributes = attributes
        for attribute in attributes:
            self.fields[f"attribute_{attribute.pk}"] = forms.ModelMultipleChoiceField(
                queryset=attribute.values.all(), required=False, label=attribute.name,
                widget=forms.CheckboxSelectMultiple)

    def clean(self):
        data = super().clean()
        self.picks = [(attribute, list(data.get(f"attribute_{attribute.pk}") or []))
                      for attribute in self.attributes if data.get(f"attribute_{attribute.pk}")]
        ProductEditService.validate_options(self.picks)
        return data

    def groups(self):
        """``[(attribute, bound field)]`` for the template."""
        return [(attribute, self[f"attribute_{attribute.pk}"]) for attribute in self.attributes]


class VariantForm(forms.Form):
    is_active = forms.BooleanField(required=False)
    sort_order = forms.IntegerField()


class StockChangeForm(forms.Form):
    change = forms.IntegerField(help_text="Units to add; negative removes them.")
    reason = forms.ChoiceField(choices=[(reason.value, reason.label) for reason in MANUAL_REASONS])
    note = forms.CharField(required=False, max_length=255)

    def __init__(self, *args, variant, **kwargs):
        super().__init__(*args, **kwargs)
        self.variant = variant

    def clean(self):
        data = super().clean()
        change = data.get("change")
        if change is not None and data.get("reason"):
            error = StockService.manual_change_error(self.variant, change, data["reason"])
            if error:
                self.add_error("change", error)
        return data


class MultipleFileInput(forms.ClearableFileInput):
    allow_multiple_selected = True


class MultipleImageField(forms.ImageField):
    """An ImageField taking several files; each is checked to be a real image (Django's documented pattern)."""

    def __init__(self, *args, **kwargs):
        kwargs.setdefault("widget", MultipleFileInput(attrs={"accept": "image/jpeg,image/png,image/webp"}))
        super().__init__(*args, **kwargs)

    def clean(self, data, initial=None):
        files = data if isinstance(data, (list, tuple)) else [data]
        if not any(files):
            return super().clean(None, initial)  # "This field is required."
        cleaned = []
        for upload in files:
            try:
                cleaned.append(super().clean(upload, initial))
            except ValidationError as error:
                raise ValidationError(f"{getattr(upload, 'name', 'File')}: {' '.join(error.messages)}")
        return cleaned


class ImageUploadForm(forms.Form):
    """Several images at once; each must be a real JPG, PNG or WebP image of at most 5 MB."""

    images = MultipleImageField(help_text="JPG, PNG or WebP, at most 5 MB each.")


class ImageForm(forms.Form):
    alt_text = forms.CharField(required=False, max_length=255, label="Alt text")
    attribute_value = forms.ModelChoiceField(queryset=None, required=False, label="Shown for",
                                             empty_label="Every variant")

    def __init__(self, *args, offered_values, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["attribute_value"].queryset = offered_values
        self.fields["attribute_value"].label_from_instance = lambda value: f"{value.attribute.name}: {value.value}"


class PriceForm(forms.Form):
    amount = forms.DecimalField(max_digits=12, decimal_places=2, min_value=Decimal("0.01"),
                                widget=forms.NumberInput(attrs={"step": "0.01", "min": "0.01"}))
    valid_from = forms.DateTimeField(widget=DATETIME_WIDGET, label="From")
    valid_until = forms.DateTimeField(widget=DATETIME_WIDGET, label="Until",
                                      help_text="The price stops at this time.")

    def clean(self):
        data = super().clean()
        valid_from, valid_until = data.get("valid_from"), data.get("valid_until")
        if valid_from and valid_until and valid_until <= valid_from:
            self.add_error("valid_until", "Must be later than the start.")
        return data


# --- attributes ------------------------------------------------------------------------------

class LowerCaseCodeForm(forms.ModelForm):
    """Codes are stored lower-case; a blank one is filled from the name when saved (None keeps blank rows apart)."""

    def clean_code(self):
        return (self.cleaned_data.get("code") or "").lower() or None


class AttributeForm(LowerCaseCodeForm):
    class Meta:
        model = Attribute
        fields = ("name", "code", "sort_order")
        help_texts = {"code": "Used in shop filter links. Filled from the name when left blank."}


class AttributeValueForm(LowerCaseCodeForm):
    class Meta:
        model = AttributeValue
        fields = ("value", "code", "swatch", "sort_order")
        widgets = {"swatch": forms.TextInput(attrs={"placeholder": "#RRGGBB", "size": 8})}


class AttributeValueFormSet(BaseInlineFormSet):
    def clean(self):
        super().clean()
        for form in self.deleted_forms:
            value = form.instance
            if value.pk and AttributeService.is_in_use(value):
                names = ", ".join(AttributeService.products_using(value))
                raise ValidationError(f'"{value.value}" is used by {names}. Remove it from those products first.')


AttributeValueInlineFormSet = inlineformset_factory(
    Attribute, AttributeValue, form=AttributeValueForm, formset=AttributeValueFormSet, extra=3, can_delete=True)


# --- catalogs --------------------------------------------------------------------------------

class CatalogForm(forms.ModelForm):
    """Create and edit a catalog. The code can only be set when creating: shop filter links use it."""

    class Meta:
        model = Catalog
        fields = ("name", "code", "description", "sort_order", "is_active")
        labels = {"is_active": "Active"}
        help_texts = {
            "name": "",
            "code": "Used in shop filter links. Can't be changed later.",
            "description": "",
            "sort_order": "Lower numbers come first in the shop.",
            "is_active": "Off hides the catalog from the shop's filters.",
        }
        widgets = {"description": forms.Textarea(attrs={"rows": 3})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["code"].validators.append(code_characters)
        if self.instance.pk:
            self.fields["code"].disabled = True

    def clean_code(self):
        if self.instance.pk:
            return self.instance.code
        code = self.cleaned_data["code"]
        if code.lower() in RESERVED_CODES:
            raise ValidationError(f'"{code}" is reserved; choose another code.')
        if Catalog.objects.filter(code=code).exists():
            raise ValidationError("Another catalog already uses this code.")
        return code


# --- delivery options ------------------------------------------------------------------------

class DeliveryOptionForm(forms.ModelForm):
    """Create and edit a delivery option. Orders copy its code, so the code is set on create only."""

    class Meta:
        model = DeliveryOption
        fields = ("name", "code", "description", "charge", "sort_order", "is_active", "districts")
        labels = {"charge": "Charge (৳)", "is_active": "Active"}
        help_texts = {
            "name": "Shown at checkout, e.g. Standard delivery.",
            "code": "Kept on every order. Can't be changed later.",
            "description": "Shown under the name, e.g. 2-3 days inside Dhaka.",
            "charge": "Orders already placed keep the charge they had.",
            "sort_order": "Lower comes first; the first one that serves an address is picked by default.",
            "is_active": "Off hides the option at checkout.",
            "districts": "",
        }
        widgets = {"districts": forms.CheckboxSelectMultiple}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["code"].validators.append(code_characters)
        self.fields["districts"].queryset = (District.objects.filter(is_active=True)
                                             .select_related("division").order_by("division__name", "name"))
        self.fields["districts"].required = False
        if self.instance.pk:
            self.fields["code"].disabled = True
            self.initial["charge"] = self.instance.charge.quantize(Decimal("0.01"))  # stored with 5 decimals

    def clean_code(self):
        if self.instance.pk:
            return self.instance.code
        code = self.cleaned_data["code"]
        if code.lower() in RESERVED_CODES:
            raise ValidationError(f'"{code}" is reserved; choose another code.')
        if DeliveryOption.objects.filter(code=code).exists():
            raise ValidationError("Another delivery option already uses this code.")
        return code

    def district_groups(self):
        """The district checkboxes grouped by division: ``[(division name, [checkbox, ...])]``."""
        division_of = {district.pk: district.division.name for district in self.fields["districts"].queryset}
        groups = {}
        for checkbox in self["districts"]:
            groups.setdefault(division_of[checkbox.data["value"].value], []).append(checkbox)
        return list(groups.items())


# --- orders ----------------------------------------------------------------------------------

class OrderStatusForm(forms.Form):
    """One move of an order. Shipping asks for the courier; cancelling needs a reason."""

    note = forms.CharField(label="Note", max_length=255, required=False,
                           help_text="Kept in the order's timeline. Customers don't see it.")
    courier_name = forms.CharField(label="Courier", max_length=64)
    tracking_number = forms.CharField(label="Tracking number", max_length=64, required=False)

    def __init__(self, *args, status, **kwargs):
        super().__init__(*args, **kwargs)
        self.status = status
        if status == "shipped":
            self.order_fields(["courier_name", "tracking_number", "note"])
        else:
            del self.fields["courier_name"], self.fields["tracking_number"]
        if status == "cancelled":
            self.fields["note"].label = "Reason"
            self.fields["note"].required = True
            self.fields["note"].help_text = "Shown to the customer with the cancellation. Stock is returned."


# --- stock settings --------------------------------------------------------------------------

class StockSettingsForm(forms.Form):
    low_stock_threshold = forms.IntegerField(
        label="Low-stock threshold", min_value=1,
        help_text="At or below this many units, shoppers see how many are left and the item counts as low.")
