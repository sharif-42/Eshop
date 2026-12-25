from datetime import date, timedelta
from decimal import Decimal

from django.contrib import messages
from django.core.exceptions import ValidationError
from django.http import Http404
from django.shortcuts import redirect, render
from django.urls import reverse
from django.views import View

from catalogs.services import CatalogService
from common.dates import NO_END_DAY, shop_today
from common.margins import margin
from dashboard.forms import (
    ImageForm,
    ImageUploadForm,
    OptionsForm,
    ProductCatalogsForm,
    PriceChangeForm,
    PriceForm,
    ProductForm,
    SpecificationInlineFormSet,
    StockChangeForm,
    VariantForm,
)
from dashboard.htmx import is_htmx
from dashboard.mixins import StaffRequiredMixin
from dashboard.services import ProductQueries
from dashboard.services.product_queries import ProductStatus, StockLevel
from inventory.services import StockService
from prices.services import PriceService
from prices.validators import day_label
from products.services import ProductEditService


def plural(count, word):
    return f"{count} {word}" if count == 1 else f"{count} {word}s"


def first_free_day(day, today):
    """The new-price form's first day: past every price, unless one runs with no end; then today."""
    return today if day > NO_END_DAY else day


def price_state(price, today) -> str:
    """off, current, scheduled or ended."""
    if not price.is_active:
        return "off"
    if price.valid_from > today:
        return "scheduled"
    return "current" if today <= price.valid_until else "ended"


# --- list and create -------------------------------------------------------------------------

class ProductListView(StaffRequiredMixin, View):
    queries_class = ProductQueries

    def get(self, request):
        filters = {
            "search": request.GET.get("search", "").strip(),
            "status": request.GET.get("status", ""),
            "catalog": request.GET.get("catalog", ""),
            "stock": request.GET.get("stock", ""),
            "ordering": request.GET.get("ordering", "newest"),
        }
        queries = self.queries_class()
        context = {
            "page": queries.list_products(**filters, page=request.GET.get("page", 1)),
            "filters": filters,
            "filtered": any(filters[key] for key in ("search", "status", "catalog", "stock")),
            "low_stock_threshold": queries.low_stock_threshold(),
        }
        if is_htmx(request):
            return render(request, "dashboard/partials/product_table.html", context)
        context |= {
            "summary": queries.summary(),
            "statuses": ProductStatus.LABELS.items(),
            "stock_levels": StockLevel.LABELS.items(),
            "catalogs": queries.catalog_choices(),
            "orderings": [("newest", "Newest"), ("name", "Name"), ("price", "Price, low first"),
                          ("-price", "Price, high first")],
        }
        return render(request, "dashboard/product_list.html", context)


class ProductCreateView(StaffRequiredMixin, View):
    template_name = "dashboard/product_new.html"
    queries_class = ProductQueries
    service_class = ProductEditService

    def get(self, request):
        form = ProductForm(catalogs=self.queries_class.catalog_choices(), initial={
            "valid_from": shop_today(), "valid_until": NO_END_DAY, "is_active": True, "track_stock": True})
        return render(request, self.template_name, {"form": form})

    def post(self, request):
        form = ProductForm(request.POST, catalogs=self.queries_class.catalog_choices())
        if not form.is_valid():
            return render(request, self.template_name, {"form": form})
        product = self.service_class().create_product(form.product_data(), request.user)
        CatalogService.set_product_catalogs(product, form.cleaned_data["catalogs"])
        messages.success(request, f"Created {product.name}. Add options, stock, images and prices in the tabs.")
        return redirect("dashboard:product-detail", code=product.code)


# --- the product page ------------------------------------------------------------------------

class ProductPageMixin(StaffRequiredMixin):
    """
    Loads the product and builds its page. The page has one tab per section, each at its own URL;
    a tab and each section's forms can also be answered on their own, for htmx.
    """

    queries_class = ProductQueries
    service_class = ProductEditService
    tabs = {
        # section: (label, URL name of the tab, template)
        "details": ("Details", "product-detail", "dashboard/partials/product_details.html"),
        "specifications": ("Specifications", "product-specifications", "dashboard/partials/product_specifications.html"),
        "catalogs": ("Catalogs", "product-catalogs", "dashboard/partials/product_catalogs.html"),
        "options": ("Options", "product-options", "dashboard/partials/product_options.html"),
        "variants": ("Variants", "product-variants", "dashboard/partials/product_variants.html"),
        "stock": ("Stock", "product-stock", "dashboard/partials/product_stock.html"),
        "images": ("Images", "image-upload", "dashboard/partials/product_images.html"),
        "prices": ("Prices", "price-create", "dashboard/partials/product_prices.html"),
    }

    def load_product(self, code):
        product = self.queries_class().find_product(code)
        if product is None:
            raise Http404("No such product.")
        return product

    def tab_url(self, product, section):
        return reverse(f"dashboard:{self.tabs[section][1]}", kwargs={"code": product.code})

    def page_context(self, product, section, **overrides):
        """The page header, the tabs and one section."""
        queries = self.queries_class()
        today = shop_today()
        context = {
            "product": product,
            "status": ProductStatus.of(product, today),
            "current_price": queries.current_price(product),
            "section": section,
            "section_label": self.tabs[section][0],
            "section_template": self.tabs[section][2],
            "tabs": [{"key": key, "label": label, "url": self.tab_url(product, key)}
                     for key, (label, _, _) in self.tabs.items()],
        }
        context.update(getattr(self, f"{section}_context")(product, queries, today, overrides))
        context.update(overrides)
        return context

    def details_context(self, product, queries, today, overrides):
        return {"details_form": ProductForm(instance=product), "summary": queries.product_summary(product)}

    def specifications_context(self, product, queries, today, overrides):
        formset = overrides.pop("specification_formset", None) or SpecificationInlineFormSet(
            instance=product, prefix="specs")
        return {"specification_formset": formset}

    def catalogs_context(self, product, queries, today, overrides):
        return {"catalogs_form": ProductCatalogsForm(catalogs=queries.catalog_choices(),
                                                     initial={"catalogs": queries.product_catalog_ids(product)})}

    def options_context(self, product, queries, today, overrides):
        picks = queries.option_picks(product)
        attributes = queries.attributes_with_values()
        variants = queries.variants(product, has_options=bool(picks))
        return {
            "options_form": OptionsForm(attributes=attributes, initial={
                f"attribute_{attribute_id}": list(value_ids) for attribute_id, value_ids in picks.items()}),
            "any_values": any(attribute.values.all() for attribute in attributes),
            "has_options": bool(picks),
            "variants_on": sum(1 for variant in variants if variant.is_active),
        }

    def variants_context(self, product, queries, today, overrides):
        picks = queries.option_picks(product)
        variants = queries.variants(product, has_options=bool(picks))
        offered = {value_id for value_ids in picks.values() for value_id in value_ids}
        variant_values = queries.variant_values(product)
        option_names = queries.option_names_by_id(product)
        for variant in variants:
            values = variant_values.get(variant.pk, [])
            variant.off_reason = self.off_reason(variant, picks, offered, {value_id for value_id, _, _ in values})
            # What keeps it from being sold: values no longer ticked, and options added after it was made.
            variant.missing_values = [name for value_id, _, name in values if value_id not in offered]
            covered = {attribute_id for _, attribute_id, _ in values}
            variant.missing_options = [name for attribute_id, name in option_names.items() if attribute_id not in covered]
        selling = [variant for variant in variants if variant.is_active]
        turned_off = [variant for variant in variants if not variant.is_active]
        return {
            "has_options": bool(picks),
            "variants": variants,
            "selling": selling,
            "turned_off": turned_off,
            "out_of_stock": sum(1 for variant in selling if product.track_stock and not product.pre_order
                                and variant.stock <= 0),
            "low_stock_threshold": queries.low_stock_threshold(),
            "option_names": queries.option_names(product),
        }

    @staticmethod
    def off_reason(variant, picks, offered, value_ids):
        """Why a variant is off: "default" (from before options), "not_offered" (a value was taken away) or "staff"."""
        if variant.is_active:
            return None
        if variant.is_default:
            return "default"
        complete = len(value_ids) == len(picks) and value_ids <= offered
        return "staff" if complete else "not_offered"

    def stock_context(self, product, queries, today, overrides):
        stock_form = overrides.pop("stock_form", None)
        has_options = bool(queries.option_picks(product))
        variants = queries.variants(product, has_options=has_options)
        for variant in variants:
            matches = stock_form is not None and stock_form.variant.pk == variant.pk
            variant.stock_form = stock_form if matches else StockChangeForm(
                variant=variant, prefix=f"stock-{variant.pk}", initial={"reason": "restock", "direction": "add"})
        threshold = queries.low_stock_threshold()
        movements = queries.recent_movements(product)
        selling = [variant for variant in variants if variant.is_active]
        turned_off = [variant for variant in variants if not variant.is_active]
        return {
            "variants": variants,
            "has_options": has_options,
            "selling": selling,
            "turned_off": turned_off,
            "off_units": sum(max(variant.stock, 0) for variant in turned_off),
            "off_with_stock": sum(1 for variant in turned_off if variant.stock > 0),
            "movements": movements,
            "low_stock_threshold": threshold,
            "stock_figures": {
                "units": sum(max(variant.stock, 0) for variant in selling),
                "low": sum(1 for variant in selling if 0 < variant.stock <= threshold),
                "out": sum(1 for variant in selling if variant.stock <= 0),
                "last_change": movements[0].created_at if movements else None,
            },
        }

    def images_context(self, product, queries, today, overrides):
        image_forms = overrides.pop("image_forms", {})
        offered_values = queries.offered_values(product)
        images = queries.images(product)
        for image in images:
            image.form = image_forms.get(image.pk) or ImageForm(
                prefix=f"image-{image.pk}", offered_values=offered_values,
                initial={"alt_text": image.alt_text, "attribute_value": image.attribute_value_id})
        return {"images": images, "upload_form": ImageUploadForm()}

    def prices_context(self, product, queries, today, overrides):
        prices = queries.price_windows(product)
        failed = overrides.pop("price_forms", {})
        failed_changes = overrides.pop("change_forms", {})
        for price in prices:
            price.state = price_state(price, today)
            price.editable = price.state in ("current", "scheduled")
            price.form = failed.get(price.pk) or PriceForm(prefix=f"price-{price.pk}", initial={
                "amount": price.amount.quantize(Decimal("0.01")), "valid_from": price.valid_from,
                "valid_until": price.valid_until})
            first_day = PriceChangeForm.first_day(price, today)
            price.can_change = price.editable and first_day <= price.valid_until
            if price.can_change:
                price.change_form = failed_changes.get(price.pk) or PriceChangeForm(
                    price=price, today=today, prefix=f"change-{price.pk}",
                    initial={"day": first_day, "valid_until": price.valid_until})
                price.change_first_day = first_day
            price.days = (price.valid_until - price.valid_from).days + 1
            price.no_end = price.valid_until >= NO_END_DAY
            price.margin = margin(price.amount, product.purchase_price)
            if product.default_price:
                price.change = round((price.amount - product.default_price) / product.default_price * 100)
                price.off = -price.change  # shown as "13% off" when the window is cheaper
        # Three states in the list: active (on now), scheduled, then inactive (over or turned off), latest first.
        for price in prices:
            price.list_state = {"current": "active", "scheduled": "scheduled"}.get(price.state, "inactive")
        active = sorted((price for price in prices if price.editable), key=lambda price: price.valid_from)
        inactive = sorted((price for price in prices if not price.editable),
                          key=lambda price: (price.valid_from, price.pk), reverse=True)
        current = next((price for price in prices if price.state == "current"), None)
        if current:
            current.days_left = (current.valid_until - today).days + 1
            current.no_end = current.valid_until >= NO_END_DAY
        upcoming = sorted((price for price in prices if price.state == "scheduled"), key=lambda price: price.valid_from)
        return {"usual_margin": margin(product.default_price, product.purchase_price),
                "current_margin": margin(current.amount, product.purchase_price) if current else None,
                "prices": prices, "price_list": active + inactive, "current_window": current, "next_window": upcoming[0] if upcoming else None,
                "price_form": PriceForm(initial={"valid_from": first_free_day(queries.next_free_day(product, today), today),
                                                 "valid_until": NO_END_DAY})}

    def render_tab(self, request, product, section, **overrides):
        """A tab: htmx gets the tabs and the section, to swap in; anything else the whole page."""
        context = self.page_context(product, section, **overrides)
        template = "dashboard/partials/product_tab.html" if is_htmx(request) else "dashboard/product_detail.html"
        return render(request, template, context)

    def respond(self, request, product, section, notice=None, error=False, **overrides):
        """
        After a section's form: htmx gets the section alone; a plain form post gets the tab again
        (on errors) or a redirect to it.
        """
        if is_htmx(request):
            context = self.page_context(product, section, **overrides)
            # Details and prices change the page header (name, status, price now): it is sent along out of band.
            context.update({"notice": notice, "notice_is_error": error, "oob_header": section in ("details", "prices")})
            return render(request, self.tabs[section][2], context)
        if error or overrides:
            return render(request, "dashboard/product_detail.html", self.page_context(product, section, **overrides))
        if notice:
            messages.success(request, notice)
        return redirect(self.tab_url(product, section))


class ProductTabMixin(ProductPageMixin):
    """GET shows the view's tab."""

    section = None

    def get(self, request, code):
        return self.render_tab(request, self.load_product(code), self.section)


class ProductDetailView(ProductTabMixin, View):
    section = "details"


class ProductStockView(ProductTabMixin, View):
    section = "stock"


class ProductVariantsView(ProductTabMixin, View):
    section = "variants"


class ProductDetailsView(ProductPageMixin, View):
    def post(self, request, code):
        product = self.load_product(code)
        form = ProductForm(request.POST, instance=product)
        if not form.is_valid():
            return self.respond(request, product, "details", error=True, details_form=form,
                                notice="Not saved. Check the fields marked below.")
        self.service_class().update_product(product, form.product_data(), request.user)
        return self.respond(request, product, "details", notice="Saved.")


class ProductSpecificationsView(ProductTabMixin, View):
    section = "specifications"

    def post(self, request, code):
        product = self.load_product(code)
        formset = SpecificationInlineFormSet(request.POST, instance=product, prefix="specs")
        if not formset.is_valid():
            return self.respond(request, product, "specifications", error=True, specification_formset=formset,
                                notice="Specifications not saved. Check the rows marked below.")
        self.service_class.save_specifications(formset)
        return self.respond(request, product, "specifications", notice="Specifications saved.")


class ProductCatalogsView(ProductTabMixin, View):
    section = "catalogs"

    def post(self, request, code):
        product = self.load_product(code)
        form = ProductCatalogsForm(request.POST, catalogs=self.queries_class.catalog_choices())
        if not form.is_valid():
            return self.respond(request, product, "catalogs", error=True, catalogs_form=form,
                                notice="Catalogs not saved.")
        CatalogService.set_product_catalogs(product, form.cleaned_data["catalogs"])
        return self.respond(request, product, "catalogs", notice="Catalogs saved.")


class ProductOptionsView(ProductTabMixin, View):
    section = "options"

    def post(self, request, code):
        product = self.load_product(code)
        form = OptionsForm(request.POST, attributes=self.queries_class.attributes_with_values())
        if not form.is_valid():
            return self.respond(request, product, "options", error=True, options_form=form,
                                notice="Options not saved.")
        created = self.service_class().save_options(product, form.picks)
        notice = f"Options saved. Created {plural(len(created), 'variant')} with stock 0." if created \
            else "Options saved."
        return self.respond(request, product, "options", notice=notice)


class VariantUpdateView(ProductPageMixin, View):
    def post(self, request, code, variant_code):
        product = self.load_product(code)
        variant = self.queries_class.find_variant(product, variant_code)
        if variant is None:
            raise Http404("No such variant.")
        form = VariantForm(request.POST)
        if not form.is_valid():
            return self.respond(request, product, "variants", error=True, notice="Enter a whole number for the order.")
        applied = self.service_class().update_variant(variant, form.cleaned_data["is_active"],
                                                      form.cleaned_data["sort_order"])
        if not applied and variant.is_active:
            return self.respond(request, product, "variants", error=True,
                                notice="A product without options keeps its one variant on. "
                                       "Turn the product off in Details instead.")
        if not applied:
            return self.respond(request, product, "variants", error=True,
                                notice=f"{variant.code} can't be turned on: its values are no longer offered.")
        return self.respond(request, product, "variants", notice=f"Saved {variant.name or variant.code}.")


class StockChangeView(ProductPageMixin, View):
    stock_service_class = StockService

    def post(self, request, code, variant_code):
        product = self.load_product(code)
        variant = self.queries_class.find_variant(product, variant_code)
        if variant is None or not product.track_stock:
            raise Http404("No such variant.")
        form = StockChangeForm(request.POST, variant=variant, prefix=f"stock-{variant.pk}")
        if not form.is_valid():
            return self.respond(request, product, "stock", error=True, stock_form=form,
                                notice="Stock not changed.", open_dialog=f"stock-{variant.pk}")
        data = form.cleaned_data
        self.stock_service_class().record(variant, data["change"], data["reason"], note=data["note"],
                                          user=request.user)
        return self.respond(request, product, "stock",
                            notice=f"{variant.name or variant.code}: stock is now {variant.stock}.")


class MovementListView(ProductPageMixin, View):
    def get(self, request, code):
        product = self.load_product(code)
        page = self.queries_class().movements_page(product, request.GET.get("page", 1))
        return render(request, "dashboard/movement_list.html", {"product": product, "page": page})


# --- images ----------------------------------------------------------------------------------

class ImageUploadView(ProductTabMixin, View):
    section = "images"

    def post(self, request, code):
        product = self.load_product(code)
        form = ImageUploadForm(request.POST, request.FILES)
        if not form.is_valid():
            return self.respond(request, product, "images", error=True, upload_form=form, notice="Nothing uploaded.")
        try:
            added = self.service_class().add_images(product, form.cleaned_data["images"])
        except ValidationError as error:
            form.add_error("images", error)
            return self.respond(request, product, "images", error=True, upload_form=form, notice="Nothing uploaded.")
        return self.respond(request, product, "images", notice=f"Added {plural(len(added), 'image')}.")


class ImageMixin(ProductPageMixin):
    def load_image(self, product, image_id):
        image = self.queries_class.find_image(product, image_id)
        if image is None:
            raise Http404("No such image.")
        return image


class ImageUpdateView(ImageMixin, View):
    def post(self, request, code, image_id):
        product = self.load_product(code)
        image = self.load_image(product, image_id)
        form = ImageForm(request.POST, prefix=f"image-{image.pk}",
                         offered_values=self.queries_class.offered_values(product))
        if not form.is_valid():
            return self.respond(request, product, "images", error=True, image_forms={image.pk: form},
                                notice="Image not saved.", open_dialog=f"image-{image.pk}")
        self.service_class.update_image(image, form.cleaned_data["alt_text"], form.cleaned_data["attribute_value"])
        return self.respond(request, product, "images", notice="Image saved.")


class ImageMoveView(ImageMixin, View):
    def post(self, request, code, image_id):
        product = self.load_product(code)
        image = self.load_image(product, image_id)
        step = -1 if request.POST.get("direction") == "up" else 1
        self.service_class().move_image(image, step)
        return self.respond(request, product, "images")


class ImageDeleteView(ImageMixin, View):
    def post(self, request, code, image_id):
        product = self.load_product(code)
        self.service_class.delete_image(self.load_image(product, image_id))
        return self.respond(request, product, "images", notice="Image deleted.")


# --- prices ----------------------------------------------------------------------------------

class PriceCreateView(ProductTabMixin, View):
    section = "prices"
    price_service_class = PriceService

    def post(self, request, code):
        product = self.load_product(code)
        form = PriceForm(request.POST)
        if form.is_valid():
            data = form.cleaned_data
            try:
                _, changes = self.price_service_class().add_price_over(
                    product, data["amount"], data["valid_from"], data["valid_until"], request.user)
                notice = "Price added." + (" Prices sharing its days were adjusted." if changes else "")
                return self.respond(request, product, "prices", notice=notice)
            except ValidationError as error:
                form.add_error(None, error.messages)
        return self.respond(request, product, "prices", error=True, price_form=form, notice="Price not added.",
                            open_dialog="price-add")


class PricePlanView(ProductPageMixin, View):
    """What adding a price for the given days would do to the others: shown in the add dialog before saving."""
    price_service_class = PriceService

    def get(self, request, code):
        product = self.load_product(code)
        # The add, edit and change-from dialogs name their fields differently (prefixes, "day").
        valid_from = self.day(request.GET, ("valid_from", "day"))
        valid_until = self.day(request.GET, ("valid_until",))
        context = {"changes": [], "error": "", "skip": request.GET.get("skip")}
        if valid_from and valid_until and valid_from <= valid_until:
            try:
                changes = self.price_service_class().plan_price(product, valid_from, valid_until)
                context["changes"] = [change for change in changes if str(change.price.pk) != context["skip"]]
            except ValidationError as error:
                context["error"] = " ".join(error.messages)
        return render(request, "dashboard/includes/price_plan.html", context)

    @staticmethod
    def day(params, names):
        for key, value in params.items():
            if key.rsplit("-", 1)[-1] in names:
                try:
                    return date.fromisoformat(value)
                except ValueError:
                    return None
        return None


class PriceUpdateView(ProductPageMixin, View):
    """
    "Edit" a price that is on now or still to come: prices are never changed, so this turns it off and
    adds a new one. Ended and turned-off prices can't be replaced.
    """
    price_service_class = PriceService

    def post(self, request, code, price_id):
        product = self.load_product(code)
        price = self.queries_class.find_price(product, price_id)
        if price is None or price_state(price, shop_today()) not in ("current", "scheduled"):
            raise Http404("No such price to change.")
        form = PriceForm(request.POST, prefix=f"price-{price.pk}")
        if form.is_valid():
            data = form.cleaned_data
            try:
                self.price_service_class().replace_price(price, data["amount"], data["valid_from"],
                                                         data["valid_until"], request.user)
                return self.respond(request, product, "prices", notice="New price added; the old one is turned off.")
            except ValidationError as error:
                form.add_error(None, error.messages)
        return self.respond(request, product, "prices", error=True, price_forms={price.pk: form},
                            notice="Price not added.", open_dialog=f"price-{price.pk}")


class PriceChangeView(ProductPageMixin, View):
    """A new price from a day: the price ends the day before, the new one starts that day."""
    price_service_class = PriceService

    def post(self, request, code, price_id):
        product = self.load_product(code)
        price = self.queries_class.find_price(product, price_id)
        today = shop_today()
        if price is None or price_state(price, today) not in ("current", "scheduled"):
            raise Http404("No such price to change.")
        form = PriceChangeForm(request.POST, price=price, today=today, prefix=f"change-{price.pk}")
        if form.is_valid():
            data = form.cleaned_data
            try:
                self.price_service_class().change_price_from(price, data["day"], data["amount"],
                                                             data["valid_until"], request.user)
                return self.respond(request, product, "prices",
                                    notice=f"New price from {day_label(data['day'])}; the one before now ends the day before.")
            except ValidationError as error:
                form.add_error(None, error.messages)
        return self.respond(request, product, "prices", error=True, change_forms={price.pk: form},
                            notice="Price not changed.", open_dialog=f"change-{price.pk}")


class PriceDeactivateView(ProductPageMixin, View):
    price_service_class = PriceService

    def post(self, request, code, price_id):
        product = self.load_product(code)
        price = self.queries_class.find_price(product, price_id)
        if price is None:
            raise Http404("No such price.")
        self.price_service_class().deactivate_price(price, request.user)
        return self.respond(request, product, "prices", notice="Price turned off.")
