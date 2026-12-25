from datetime import timedelta
from decimal import Decimal

from django import forms
from django.core.exceptions import ValidationError
from django.core.validators import RegexValidator
from django.forms import BaseInlineFormSet, inlineformset_factory
from django.utils.text import slugify

from inventory.constants import MANUAL_REASONS
from inventory.services import StockService
from catalogs.models import Catalog
from common.dates import shop_today
from common.images import MAX_IMAGE_SIDE
from locations.models import District
from orders.models import DeliveryOption
from products.models import (
    MAX_SPECIFICATIONS,
    Attribute,
    AttributeValue,
    Brand,
    Product,
    ProductSpecification,
    ProductVariant,
)
from products.services import AttributeService, ProductEditService
from promotions.models import Promotion

DATE_WIDGET = forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d")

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
    """
    Create and edit a product. The code can only be set when creating. Catalogs are picked here
    only when creating (pass ``catalogs``); after that they have their own tab.
    """

    catalogs = forms.ModelMultipleChoiceField(queryset=None, required=False, widget=forms.CheckboxSelectMultiple)

    class Meta:
        model = Product
        fields = ("code", "name", "brand", "short_description", "long_description", "default_price", "purchase_price",
                  "valid_from", "valid_until", "track_stock", "pre_order", "is_active")
        labels = {
            "default_price": "Price",
            "purchase_price": "Purchase price",
            "pre_order": "Pre-order",
            "is_active": "Active",
        }
        help_texts = {
            "name": "",
            "code": "Used in shop links and variant codes. Can't be changed later.",
            "brand": "Who makes it. Optional; add brands under Brands.",
            "long_description": "Shown on the product page.",
            "default_price": "Used on every day no other price covers.",
            "purchase_price": "What one unit costs the shop. Staff only; used for margins and order profit.",
            "valid_from": "First day the product shows in the shop.",
            "valid_until": "Last day it shows; it leaves the shop after this day.",
            "short_description": "One or two lines, shown in lists.",
            "track_stock": "Off: unlimited, never out of stock (e.g. a service).",
            "pre_order": "Can be ordered when out of stock.",
            "is_active": "Off hides the product everywhere.",
        }
        widgets = {
            "valid_from": DATE_WIDGET,
            "valid_until": DATE_WIDGET,
            "short_description": forms.Textarea(attrs={"rows": 2}),
            "long_description": forms.Textarea(attrs={"rows": 6}),
            "default_price": forms.NumberInput(attrs={"step": "0.01", "min": "0"}),
        }

    def __init__(self, *args, catalogs=None, **kwargs):
        super().__init__(*args, **kwargs)
        if catalogs is None:
            del self.fields["catalogs"]
        else:
            self.fields["catalogs"].queryset = catalogs
            self.fields["catalogs"].label_from_instance = lambda catalog: catalog.name
        self.fields["code"].validators.append(code_characters)
        self.fields["brand"].queryset = Brand.objects.order_by("name")
        self.fields["brand"].empty_label = "No brand"
        self.fields["brand"].label_from_instance = lambda brand: brand.name if brand.is_active else f"{brand.name} (off)"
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
        if valid_from and valid_until and valid_until < valid_from:
            self.add_error("valid_until", "Can't be before the first day.")
        return data

    def product_data(self) -> dict:
        """The model fields of the cleaned form (without catalogs)."""
        return {name: value for name, value in self.cleaned_data.items() if name != "catalogs"}


class ProductCatalogsForm(forms.Form):
    """The catalogs a product is in."""

    catalogs = forms.ModelMultipleChoiceField(queryset=None, required=False, widget=forms.CheckboxSelectMultiple)

    def __init__(self, *args, catalogs, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["catalogs"].queryset = catalogs
        self.fields["catalogs"].label_from_instance = lambda catalog: catalog.name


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
    """Add or remove a number of units; ``cleaned_data["change"]`` is the signed change."""
    ADD, REMOVE = "add", "remove"
    REASON_HINTS = {"restock": "A new delivery", "adjustment": "A count correction, damage or loss"}

    direction = forms.ChoiceField(choices=[(ADD, "Add"), (REMOVE, "Remove")], initial=ADD, required=False,
                                  widget=forms.RadioSelect)
    quantity = forms.IntegerField(min_value=1, label="Units",
                                  widget=forms.NumberInput(attrs={"min": "1", "step": "1", "inputmode": "numeric"}))
    reason = forms.ChoiceField(choices=[(reason.value, reason.label) for reason in MANUAL_REASONS])
    note = forms.CharField(required=False, max_length=255, label="Note (optional)",
                           widget=forms.TextInput(attrs={"placeholder": "e.g. Supplier invoice 1042"}))

    def __init__(self, *args, variant, **kwargs):
        super().__init__(*args, **kwargs)
        self.variant = variant

    def reason_choices(self):
        return [(value, label, self.REASON_HINTS.get(value, "")) for value, label in self.fields["reason"].choices]

    def clean(self):
        data = super().clean()
        quantity = data.get("quantity")
        if quantity is None or not data.get("reason"):
            return data
        data["change"] = -quantity if data.get("direction") == self.REMOVE else quantity
        error = StockService.manual_change_error(self.variant, data["change"], data["reason"])
        if error:
            self.add_error("quantity", error)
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

    images = MultipleImageField(help_text="JPG, PNG or WebP, at most 5 MB each. Larger photos are scaled down to "
                                          f"{MAX_IMAGE_SIDE} px and saved as WebP.")


class ImageForm(forms.Form):
    alt_text = forms.CharField(required=False, max_length=255, label="Alt text")
    attribute_value = forms.ModelChoiceField(queryset=None, required=False, label="Shown for",
                                             empty_label="Every variant")

    def __init__(self, *args, offered_values, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["attribute_value"].queryset = offered_values
        self.fields["attribute_value"].label_from_instance = lambda value: f"{value.attribute.name}: {value.value}"


class CatalogImageForm(forms.Form):
    alt_text = forms.CharField(required=False, max_length=255, label="Alt text")


class PriceForm(forms.Form):
    amount = forms.DecimalField(max_digits=12, decimal_places=2, min_value=Decimal("0.01"), label="Price",
                                widget=forms.NumberInput(attrs={"step": "0.01", "min": "0.01", "placeholder": "0.00",
                                                                "inputmode": "decimal"}))
    valid_from = forms.DateField(widget=DATE_WIDGET, label="From", help_text="First day of the price.")
    valid_until = forms.DateField(widget=DATE_WIDGET, label="Until",
                                  help_text="Last day of the price, included.")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.today = shop_today()
        # A price can't end in the past, whether new or replacing one; the date picker offers no earlier day.
        self.fields["valid_until"].widget.attrs["min"] = f"{self.today:%Y-%m-%d}"

    def clean(self):
        data = super().clean()
        valid_from, valid_until = data.get("valid_from"), data.get("valid_until")
        if valid_until and valid_until < self.today:
            self.add_error("valid_until", f"Can't be in the past: pick {self.today.day} {self.today:%b %Y} or later.")
        elif valid_from and valid_until and valid_until < valid_from:
            self.add_error("valid_until", "Can't be before the first day.")
        return data


class PriceChangeForm(forms.Form):
    """A new price from a day inside an existing one (PriceService.change_price_from)."""
    day = forms.DateField(widget=DATE_WIDGET, label="New price from")
    amount = forms.DecimalField(max_digits=12, decimal_places=2, min_value=Decimal("0.01"), label="New price",
                                widget=forms.NumberInput(attrs={"step": "0.01", "min": "0.01", "placeholder": "0.00",
                                                                "inputmode": "decimal"}))
    valid_until = forms.DateField(widget=DATE_WIDGET, label="New price until")

    def __init__(self, *args, price, today, **kwargs):
        super().__init__(*args, **kwargs)
        self.price, self.today = price, today
        self.fields["valid_until"].widget.attrs["min"] = f"{self.first_day(price, today):%Y-%m-%d}"

    @staticmethod
    def first_day(price, today):
        """The earliest day a new price can start: after the price's first day, and not in the past."""
        return max(price.valid_from + timedelta(days=1), today)

    def clean(self):
        data = super().clean()
        day, valid_until = data.get("day"), data.get("valid_until")
        if day:
            first = self.first_day(self.price, self.today)
            if not first <= day <= self.price.valid_until:
                self.add_error("day", f"Pick a day from {first:%-d %b %Y} to {self.price.valid_until:%-d %b %Y}.")
        if day and valid_until and valid_until < day:
            self.add_error("valid_until", "Can't be before the first day.")
        return data


# --- brands ----------------------------------------------------------------------------------

class BrandForm(forms.ModelForm):
    """Create and edit a brand. The code is made from the name when left empty, and set on create only."""

    class Meta:
        model = Brand
        fields = ("name", "code", "is_active")
        labels = {"is_active": "Active"}
        help_texts = {
            "name": "As the maker writes it, e.g. Apple, Samsonite.",
            "code": "Used in shop filter links. Leave empty to make it from the name. Can't be changed later.",
            "is_active": "Off hides the brand in the shop; its products stay on sale.",
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["code"].required = False
        self.fields["code"].validators.append(code_characters)
        if self.instance.pk:
            self.fields["code"].disabled = True

    def clean_name(self):
        return " ".join(self.cleaned_data["name"].split())

    def clean(self):
        data = super().clean()
        if self.instance.pk:
            data["code"] = self.instance.code
            return data
        if self.errors.get("code") or self.errors.get("name"):
            return data
        code = (data.get("code") or slugify(data["name"])).lower()
        if not code:
            self.add_error("code" if data.get("code") else "name", "Give a code using letters, digits, - and _.")
        elif code in RESERVED_CODES:
            self.add_error("code", f'"{code}" is reserved; choose another code.')
        elif Brand.objects.filter(code=code).exists():
            self.add_error("code", "Another brand already uses this code.")
        data["code"] = code
        self.instance.code = code
        return data


# --- specifications --------------------------------------------------------------------------

class SpecificationForm(forms.ModelForm):
    """One row of a product's spec sheet."""

    class Meta:
        model = ProductSpecification
        fields = ("group", "name", "value", "sort_order")
        widgets = {
            "group": forms.TextInput(attrs={"placeholder": "None"}),
            "name": forms.TextInput(attrs={"placeholder": "e.g. Material", "data-focus": ""}),
            "value": forms.TextInput(attrs={"placeholder": "e.g. Full-grain leather"}),
        }

    def has_changed(self):
        """A new row with neither a name nor a value is a blank row, skipped, even with a position filled in."""
        if not self.instance.pk and not any(
                (self.data.get(self.add_prefix(field)) or "").strip() for field in ("group", "name", "value")):
            return False
        return super().has_changed()


SpecificationInlineFormSet = inlineformset_factory(
    Product, ProductSpecification, form=SpecificationForm, extra=1, can_delete=True,
    max_num=MAX_SPECIFICATIONS, validate_max=True)


# --- attributes ------------------------------------------------------------------------------

class LowerCaseCodeForm(forms.ModelForm):
    """Codes are stored lower-case; a blank one is filled from the name when saved (None keeps blank rows apart)."""

    def clean_code(self):
        return (self.cleaned_data.get("code") or "").lower() or None


class AttributeForm(LowerCaseCodeForm):
    class Meta:
        model = Attribute
        fields = ("name", "code", "sort_order")
        labels = {"code": "Link code", "sort_order": "Position"}
        help_texts = {
            "name": "Shown to shoppers, e.g. Size or Colour.",
            "code": "Used in shop filter links (?options=size:m). Filled from the name when left blank.",
            "sort_order": "Lower numbers are shown first on every product, e.g. Size before Colour.",
        }


class AttributeValueForm(LowerCaseCodeForm):
    class Meta:
        model = AttributeValue
        fields = ("value", "code", "swatch", "sort_order")
        widgets = {
            "value": forms.TextInput(attrs={"placeholder": "e.g. M or Red"}),
            "code": forms.TextInput(attrs={"placeholder": "Filled for you"}),
            "swatch": forms.TextInput(attrs={"placeholder": "None", "size": 8, "data-swatch-text": ""}),
        }

    def has_changed(self):
        """A new row with no value is a blank row, skipped, even if the page filled in its position."""
        if not self.instance.pk and not (self.data.get(self.add_prefix("value")) or "").strip():
            return False
        return super().has_changed()


class AttributeValueFormSet(BaseInlineFormSet):
    def clean(self):
        super().clean()
        for form in self.deleted_forms:
            value = form.instance
            if value.pk and AttributeService.is_in_use(value):
                names = ", ".join(AttributeService.products_using(value))
                raise ValidationError(f'"{value.value}" is used by {names}. Remove it from those products first.')


AttributeValueInlineFormSet = inlineformset_factory(
    Attribute, AttributeValue, form=AttributeValueForm, formset=AttributeValueFormSet, extra=1, can_delete=True)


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


# --- promotions ------------------------------------------------------------------------------

class PromotionForm(forms.ModelForm):
    """
    Create and edit a home-page promotion. It links to one catalog or one product (``link_type`` says
    which; the other is cleared). ``product`` is a product code, picked from the search on the page.
    """

    CATALOG, PRODUCT = "catalog", "product"
    link_type = forms.ChoiceField(choices=[(CATALOG, "A catalog"), (PRODUCT, "A product")], label="Button opens",
                                  widget=forms.RadioSelect)
    product = forms.CharField(required=False, max_length=128, label="Product")

    class Meta:
        model = Promotion
        fields = ("title", "text", "button_label", "link_type", "catalog", "product", "image", "image_alt",
                  "starts_at", "ends_at", "sort_order", "is_active")
        labels = {"text": "Line under the title", "image_alt": "Image alt text", "starts_at": "First day",
                  "ends_at": "Last day", "sort_order": "Position", "is_active": "On"}
        help_texts = {
            "title": "A short headline, e.g. Eid collection is here.",
            "text": "Optional, one line.",
            "button_label": "e.g. Shop now.",
            "catalog": "",
            "image": "Optional. JPG, PNG or WebP, at most 5 MB.",
            "starts_at": "Shows from this day (the shop's day).",
            "ends_at": "Shows until the end of this day. 31 Dec 2099 or empty: runs until you turn it off.",
            "sort_order": "When several are live, the lowest number shows; on a tie, the newest.",
            "is_active": "Off hides it, whatever the dates.",
        }
        widgets = {
            "starts_at": DATE_WIDGET,
            "ends_at": DATE_WIDGET,
            "image": forms.ClearableFileInput(attrs={"accept": "image/jpeg,image/png,image/webp"}),
        }

    def __init__(self, *args, catalogs, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["catalog"].queryset = catalogs
        self.fields["catalog"].required = False
        self.fields["catalog"].empty_label = "Pick a catalog"
        self.fields["catalog"].label_from_instance = (
            lambda catalog: catalog.name if catalog.is_active else f"{catalog.name} (off)")
        if self.instance.pk:
            self.initial["link_type"] = self.instance.link_type
            self.initial["product"] = self.instance.product.code if self.instance.product_id else ""
        else:
            self.initial.setdefault("link_type", self.CATALOG)

    def clean(self):
        data = super().clean()
        if data.get("link_type") == self.PRODUCT:
            data["catalog"] = None
            data["product"] = self._product(data.get("product"))
        else:
            data["product"] = None  # a product ticked earlier is ignored
            if data.get("link_type") == self.CATALOG and not data.get("catalog") and "catalog" not in self.errors:
                self.add_error("catalog", "Pick the catalog the button opens.")
        starts_at, ends_at = data.get("starts_at"), data.get("ends_at")
        if starts_at and ends_at and ends_at < starts_at:
            self.add_error("ends_at", "Can't be before the first day.")
        return data

    def _product(self, code):
        """The product with ``code``; adds an error and returns None when it's missing or unknown."""
        code = (code or "").strip()
        product = Product.objects.filter(code=code).first() if code else None
        if product is None:
            self.add_error("product", f'No product has the code "{code}".' if code
                           else "Pick the product the button opens.")
        return product

    def promotion_data(self) -> dict:
        """The model fields of the cleaned form."""
        return {name: value for name, value in self.cleaned_data.items() if name != "link_type"}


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
