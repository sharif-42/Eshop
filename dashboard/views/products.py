from django.contrib import messages
from django.core.exceptions import ValidationError
from django.http import Http404
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views import View

from catalogs.services import CatalogService
from dashboard.forms import (
    ImageForm,
    ImageUploadForm,
    OptionsForm,
    PriceForm,
    ProductForm,
    StockChangeForm,
    VariantForm,
)
from dashboard.htmx import is_htmx
from dashboard.mixins import StaffRequiredMixin
from dashboard.services import ProductQueries
from dashboard.services.product_queries import ProductStatus, StockLevel
from inventory.services import StockService
from prices.services import PriceService
from products.services import ProductEditService


def plural(count, word):
    return f"{count} {word}" if count == 1 else f"{count} {word}s"


def price_state(price, now) -> str:
    """off, current, scheduled or ended."""
    if not price.is_active:
        return "off"
    if price.valid_from > now:
        return "scheduled"
    return "current" if now < price.valid_until else "ended"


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
            "valid_from": timezone.now().replace(second=0, microsecond=0), "is_active": True, "track_stock": True})
        return render(request, self.template_name, {"form": form})

    def post(self, request):
        form = ProductForm(request.POST, catalogs=self.queries_class.catalog_choices())
        if not form.is_valid():
            return render(request, self.template_name, {"form": form})
        product = self.service_class().create_product(form.product_data(), request.user)
        CatalogService.set_product_catalogs(product, form.cleaned_data["catalogs"])
        messages.success(request, f"Created {product.name}. Add options, stock, images and prices below.")
        return redirect("dashboard:product-detail", code=product.code)


# --- the product page ------------------------------------------------------------------------

class ProductPageMixin(StaffRequiredMixin):
    """Loads the product and builds the product page; each section can be answered on its own."""

    queries_class = ProductQueries
    service_class = ProductEditService
    section_templates = {
        "details": "dashboard/partials/product_details.html",
        "variants": "dashboard/partials/product_variants.html",
        "images": "dashboard/partials/product_images.html",
        "prices": "dashboard/partials/product_prices.html",
    }

    def load_product(self, code):
        product = self.queries_class().find_product(code)
        if product is None:
            raise Http404("No such product.")
        return product

    def page_context(self, product, **overrides):
        queries = self.queries_class()
        attributes = queries.attributes_with_values()
        picks = queries.option_picks(product)
        offered_values = queries.offered_values(product)
        stock_form = overrides.pop("stock_form", None)
        image_forms = overrides.pop("image_forms", {})
        variants = queries.variants(product, has_options=bool(picks))
        for variant in variants:
            matches = stock_form is not None and stock_form.variant.pk == variant.pk
            variant.stock_form = stock_form if matches else StockChangeForm(
                variant=variant, prefix=f"stock-{variant.pk}", initial={"reason": "restock"})
        images = queries.images(product)
        for image in images:
            image.form = image_forms.get(image.pk) or ImageForm(
                prefix=f"image-{image.pk}", offered_values=offered_values,
                initial={"alt_text": image.alt_text, "attribute_value": image.attribute_value_id})
        now = timezone.now()
        prices = queries.price_windows(product)
        for price in prices:
            price.state = price_state(price, now)
        context = {
            "product": product,
            "status": ProductStatus.of(product, now),
            "current_price": queries.current_price(product),
            "details_form": ProductForm(instance=product, catalogs=queries.catalog_choices(),
                                        initial={"catalogs": queries.product_catalog_ids(product)}),
            "options_form": OptionsForm(attributes=attributes, initial={
                f"attribute_{attribute_id}": list(value_ids) for attribute_id, value_ids in picks.items()}),
            "has_options": bool(picks),
            "variants": variants,
            "hidden_stock": list(ProductEditService.inactive_variants_with_stock(product)),
            "movements": queries.recent_movements(product),
            "low_stock_threshold": queries.low_stock_threshold(),
            "images": images,
            "upload_form": ImageUploadForm(),
            "prices": prices,
            "price_form": PriceForm(),
        }
        context.update(overrides)
        return context

    def respond(self, request, product, section, notice=None, error=False, **overrides):
        """
        After a section's form: htmx gets the section alone; a plain form post gets the page again
        (on errors) or a redirect to it.
        """
        if is_htmx(request):
            context = self.page_context(product, **overrides)
            # Details and prices change the page header (name, status, price now): it is sent along out of band.
            context.update({"notice": notice, "notice_is_error": error, "oob_header": section in ("details", "prices")})
            return render(request, self.section_templates[section], context)
        if error or overrides:
            context = self.page_context(product, **overrides)
            return render(request, "dashboard/product_detail.html", context, status=200)
        if notice:
            messages.success(request, notice)
        return redirect(f"{reverse('dashboard:product-detail', kwargs={'code': product.code})}#{section}")


class ProductDetailView(ProductPageMixin, View):
    def get(self, request, code):
        product = self.load_product(code)
        return render(request, "dashboard/product_detail.html", self.page_context(product))


class ProductDetailsView(ProductPageMixin, View):
    def post(self, request, code):
        product = self.load_product(code)
        form = ProductForm(request.POST, instance=product, catalogs=self.queries_class.catalog_choices())
        if not form.is_valid():
            return self.respond(request, product, "details", error=True, details_form=form,
                                notice="Not saved. Check the fields marked below.")
        self.service_class().update_product(product, form.product_data(), request.user)
        CatalogService.set_product_catalogs(product, form.cleaned_data["catalogs"])
        return self.respond(request, product, "details", notice="Saved.")


class ProductOptionsView(ProductPageMixin, View):
    def post(self, request, code):
        product = self.load_product(code)
        form = OptionsForm(request.POST, attributes=self.queries_class.attributes_with_values())
        if not form.is_valid():
            return self.respond(request, product, "variants", error=True, options_form=form,
                                notice="Options not saved.")
        created = self.service_class().save_options(product, form.picks)
        notice = f"Options saved. Created {plural(len(created), 'variant')} with stock 0." if created \
            else "Options saved."
        return self.respond(request, product, "variants", notice=notice)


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
            return self.respond(request, product, "variants", error=True, stock_form=form,
                                notice="Stock not changed.", open_dialog=f"stock-{variant.pk}")
        data = form.cleaned_data
        self.stock_service_class().record(variant, data["change"], data["reason"], note=data["note"],
                                          user=request.user)
        return self.respond(request, product, "variants",
                            notice=f"{variant.name or variant.code}: stock is now {variant.stock}.")


class MovementListView(ProductPageMixin, View):
    def get(self, request, code):
        product = self.load_product(code)
        page = self.queries_class().movements_page(product, request.GET.get("page", 1))
        return render(request, "dashboard/movement_list.html", {"product": product, "page": page})


# --- images ----------------------------------------------------------------------------------

class ImageUploadView(ProductPageMixin, View):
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
                                notice="Image not saved.")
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

class PriceCreateView(ProductPageMixin, View):
    price_service_class = PriceService

    def post(self, request, code):
        product = self.load_product(code)
        form = PriceForm(request.POST)
        if form.is_valid():
            data = form.cleaned_data
            try:
                self.price_service_class().add_price(product, data["amount"], data["valid_from"],
                                                     data["valid_until"], request.user)
                return self.respond(request, product, "prices", notice="Price window added.")
            except ValidationError as error:
                form.add_error(None, error.messages)
        return self.respond(request, product, "prices", error=True, price_form=form, notice="Price not added.")


class PriceDeactivateView(ProductPageMixin, View):
    price_service_class = PriceService

    def post(self, request, code, price_id):
        product = self.load_product(code)
        price = self.queries_class.find_price(product, price_id)
        if price is None:
            raise Http404("No such price.")
        self.price_service_class().deactivate_price(price, request.user)
        return self.respond(request, product, "prices", notice="Price window turned off.")
