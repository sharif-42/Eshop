from django.contrib import messages
from django.core.exceptions import ValidationError
from django.http import Http404
from django.shortcuts import redirect, render
from django.urls import reverse
from django.views import View

from catalogs.services import CatalogService
from dashboard.forms import CatalogForm, CatalogImageForm, ImageUploadForm
from dashboard.htmx import is_htmx
from dashboard.mixins import StaffRequiredMixin
from dashboard.services import CatalogQueries
from dashboard.views.products import plural


class CatalogListView(StaffRequiredMixin, View):
    queries_class = CatalogQueries

    def get(self, request):
        search = request.GET.get("search", "").strip()
        context = {"page": self.queries_class().list_catalogs(search, request.GET.get("page", 1)), "search": search}
        template = "dashboard/partials/catalog_table.html" if is_htmx(request) else "dashboard/catalog_list.html"
        return render(request, template, context)


class CatalogCreateView(StaffRequiredMixin, View):
    template_name = "dashboard/catalog_form.html"
    service_class = CatalogService

    def get(self, request):
        return render(request, self.template_name, {"form": CatalogForm(initial={"is_active": True})})

    def post(self, request):
        form = CatalogForm(request.POST)
        if not form.is_valid():
            return render(request, self.template_name, {"form": form})
        catalog = self.service_class().create_catalog(form.cleaned_data, request.user)
        messages.success(request, f"Created {catalog.name}. Add its products on the Products tab.")
        return redirect("dashboard:catalog-detail", code=catalog.code)


class CatalogPageMixin(StaffRequiredMixin):
    """
    Loads the catalog and builds its page: one tab per section, each at its own URL, like the product
    page. Tab links swap ``#catalog-tab`` with htmx; any tab URL also loads as a whole page.
    """

    queries_class = CatalogQueries
    service_class = CatalogService
    tabs = {
        # section: (label, URL name of the tab, template)
        "details": ("Details", "catalog-detail", "dashboard/partials/catalog_details.html"),
        "products": ("Products", "catalog-products", "dashboard/partials/catalog_products.html"),
        "images": ("Images", "catalog-images", "dashboard/partials/catalog_images.html"),
    }

    def load_catalog(self, code):
        catalog = self.queries_class().find_catalog(code)
        if catalog is None:
            raise Http404("No such catalog.")
        return catalog

    def tab_url(self, catalog, section):
        return reverse(f"dashboard:{self.tabs[section][1]}", kwargs={"code": catalog.code})

    def page_context(self, catalog, section, **overrides):
        """The page header, the tabs and one section."""
        queries = self.queries_class()
        counts = queries.product_counts(catalog)
        context = {
            "catalog": catalog,
            "product_count": counts["total"],
            "on_sale_count": counts["on_sale"],
            "section": section,
            "section_label": self.tabs[section][0],
            "section_template": self.tabs[section][2],
            "tabs": [{"key": key, "label": label, "url": self.tab_url(catalog, key)}
                     for key, (label, _, _) in self.tabs.items()],
        }
        if section == "details":
            context["form"] = CatalogForm(instance=catalog)
        elif section == "images":
            context.update(self.images_context(catalog, overrides))
        else:
            context.update(self.products_context(catalog))
        context.update(overrides)
        return context

    def images_context(self, catalog, overrides):
        image_forms = overrides.pop("image_forms", {})
        images = self.queries_class.images(catalog)
        for image in images:
            image.form = image_forms.get(image.pk) or CatalogImageForm(
                prefix=f"image-{image.pk}", initial={"alt_text": image.alt_text})
        return {"images": images, "upload_form": ImageUploadForm()}

    def products_context(self, catalog, search="", notice=None):
        queries = self.queries_class()
        return {"catalog": catalog, "products": queries.products(catalog), "search": search,
                "candidates": queries.products_to_add(catalog, search), "notice": notice}

    def render_tab(self, request, catalog, section, **overrides):
        """A tab: htmx gets the tabs and the section, to swap in; anything else the whole page."""
        context = self.page_context(catalog, section, **overrides)
        template = "dashboard/partials/catalog_tab.html" if is_htmx(request) else "dashboard/catalog_form.html"
        return render(request, template, context)

    def render_products(self, request, catalog, search="", notice=None):
        """The products card: alone for htmx, otherwise back to the Products tab."""
        if is_htmx(request):
            return render(request, "dashboard/partials/catalog_products.html",
                          self.products_context(catalog, search, notice))
        if notice:
            messages.success(request, notice)
        return redirect(self.tab_url(catalog, "products"))


    def render_images(self, request, catalog, notice=None, error=False, **overrides):
        """
        After an images form: htmx gets the Images section alone; a plain form post gets the tab
        again (on errors) or a redirect to it.
        """
        if is_htmx(request):
            context = self.page_context(catalog, "images", **overrides)
            context.update({"notice": notice, "notice_is_error": error})
            return render(request, "dashboard/partials/catalog_images.html", context)
        if error or overrides:
            return render(request, "dashboard/catalog_form.html", self.page_context(catalog, "images", **overrides))
        if notice:
            messages.success(request, notice)
        return redirect(self.tab_url(catalog, "images"))


class CatalogDetailView(CatalogPageMixin, View):
    """The Details tab; POST saves the details."""

    def get(self, request, code):
        return self.render_tab(request, self.load_catalog(code), "details")

    def post(self, request, code):
        catalog = self.load_catalog(code)
        form = CatalogForm(request.POST, instance=catalog)
        if not form.is_valid():
            catalog.refresh_from_db()  # the header keeps the saved name, not the refused one
            return self.respond_details(request, catalog, form=form, notice="Not saved. Check the fields marked below.",
                                        notice_is_error=True)
        self.service_class.update_catalog(catalog, form.cleaned_data, request.user)
        if not is_htmx(request):
            messages.success(request, f"Saved {catalog.name}.")
            return redirect(self.tab_url(catalog, "details"))
        return self.respond_details(request, catalog, notice="Saved.")

    def respond_details(self, request, catalog, **overrides):
        """htmx gets the Details section with the page header out of band (name and status may change)."""
        if not is_htmx(request):
            return self.render_tab(request, catalog, "details", **overrides)
        context = self.page_context(catalog, "details", oob_header=True, **overrides)
        return render(request, "dashboard/partials/catalog_details.html", context)


class CatalogProductsView(CatalogPageMixin, View):
    """
    The Products tab. GET with ``search`` (the search box) returns only the products to add; POST adds
    one (``product`` = its code).
    """

    def get(self, request, code):
        catalog = self.load_catalog(code)
        if "search" not in request.GET:
            return self.render_tab(request, catalog, "products")
        search = request.GET["search"].strip()
        if is_htmx(request):  # the search box swaps only its results, keeping its focus
            return render(request, "dashboard/partials/catalog_candidates.html",
                          self.products_context(catalog, search))
        return self.render_tab(request, catalog, "products", **self.products_context(catalog, search))

    def post(self, request, code):
        catalog = self.load_catalog(code)
        product = self.queries_class.find_product(request.POST.get("product", ""))
        if product is None:
            raise Http404("No such product.")
        search = request.POST.get("search", "").strip()
        added = self.service_class.add_product(catalog, product)
        notice = f"Added {product.name}." if added else f"{product.name} is already in this catalog."
        return self.render_products(request, catalog, search, notice)


class CatalogProductRemoveView(CatalogPageMixin, View):
    def post(self, request, code, product_code):
        catalog = self.load_catalog(code)
        product = self.queries_class.find_product(product_code)
        if product is None:
            raise Http404("No such product.")
        self.service_class.remove_product(catalog, product)
        return self.render_products(request, catalog, notice=f"Removed {product.name}.")


# --- images ----------------------------------------------------------------------------------

class CatalogImageUploadView(CatalogPageMixin, View):
    """The Images tab; POST adds the uploaded images after the existing ones."""

    def get(self, request, code):
        return self.render_tab(request, self.load_catalog(code), "images")

    def post(self, request, code):
        catalog = self.load_catalog(code)
        form = ImageUploadForm(request.POST, request.FILES)
        if not form.is_valid():
            return self.render_images(request, catalog, error=True, upload_form=form, notice="Nothing uploaded.")
        try:
            added = self.service_class().add_images(catalog, form.cleaned_data["images"])
        except ValidationError as error:
            form.add_error("images", error)
            return self.render_images(request, catalog, error=True, upload_form=form, notice="Nothing uploaded.")
        return self.render_images(request, catalog, notice=f"Added {plural(len(added), 'image')}.")


class CatalogImageMixin(CatalogPageMixin):
    def load_image(self, catalog, image_id):
        image = self.queries_class.find_image(catalog, image_id)
        if image is None:
            raise Http404("No such image.")
        return image


class CatalogImageUpdateView(CatalogImageMixin, View):
    def post(self, request, code, image_id):
        catalog = self.load_catalog(code)
        image = self.load_image(catalog, image_id)
        form = CatalogImageForm(request.POST, prefix=f"image-{image.pk}")
        if not form.is_valid():
            return self.render_images(request, catalog, error=True, image_forms={image.pk: form},
                                      notice="Image not saved.", open_dialog=f"image-{image.pk}")
        self.service_class.update_image(image, form.cleaned_data["alt_text"])
        return self.render_images(request, catalog, notice="Image saved.")


class CatalogImageMoveView(CatalogImageMixin, View):
    def post(self, request, code, image_id):
        catalog = self.load_catalog(code)
        image = self.load_image(catalog, image_id)
        step = -1 if request.POST.get("direction") == "up" else 1
        self.service_class().move_image(image, step)
        return self.render_images(request, catalog)


class CatalogImageDeleteView(CatalogImageMixin, View):
    def post(self, request, code, image_id):
        catalog = self.load_catalog(code)
        self.service_class.delete_image(self.load_image(catalog, image_id))
        return self.render_images(request, catalog, notice="Image deleted.")
