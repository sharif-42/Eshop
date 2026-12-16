from django.contrib import messages
from django.http import Http404
from django.shortcuts import redirect, render
from django.views import View

from catalogs.services import CatalogService
from dashboard.forms import CatalogForm
from dashboard.htmx import is_htmx
from dashboard.mixins import StaffRequiredMixin
from dashboard.services import CatalogQueries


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
        messages.success(request, f"Created {catalog.name}. Add its products below.")
        return redirect("dashboard:catalog-detail", code=catalog.code)


class CatalogPageMixin(StaffRequiredMixin):
    queries_class = CatalogQueries
    service_class = CatalogService

    def load_catalog(self, code):
        catalog = self.queries_class().find_catalog(code)
        if catalog is None:
            raise Http404("No such catalog.")
        return catalog

    def products_context(self, catalog, search="", notice=None):
        queries = self.queries_class()
        return {"catalog": catalog, "products": queries.products(catalog), "search": search,
                "candidates": queries.products_to_add(catalog, search), "notice": notice}

    def render_products(self, request, catalog, search="", notice=None):
        """The products card: alone for htmx, otherwise back to the page."""
        if is_htmx(request):
            return render(request, "dashboard/partials/catalog_products.html",
                          self.products_context(catalog, search, notice))
        if notice:
            messages.success(request, notice)
        return redirect("dashboard:catalog-detail", code=catalog.code)


class CatalogDetailView(CatalogPageMixin, View):
    template_name = "dashboard/catalog_form.html"

    def get(self, request, code):
        catalog = self.load_catalog(code)
        return self.show(request, catalog, CatalogForm(instance=catalog))

    def post(self, request, code):
        catalog = self.load_catalog(code)
        form = CatalogForm(request.POST, instance=catalog)
        if not form.is_valid():
            return self.show(request, catalog, form)
        self.service_class.update_catalog(catalog, form.cleaned_data, request.user)
        messages.success(request, f"Saved {catalog.name}.")
        return redirect("dashboard:catalog-detail", code=catalog.code)

    def show(self, request, catalog, form):
        return render(request, self.template_name, {"form": form, **self.products_context(catalog)})


class CatalogProductsView(CatalogPageMixin, View):
    """GET searches for products to add; POST adds one (``product`` = its code)."""

    def get(self, request, code):
        catalog = self.load_catalog(code)
        search = request.GET.get("search", "").strip()
        if is_htmx(request):  # the search box swaps only its results, keeping its focus
            return render(request, "dashboard/partials/catalog_candidates.html",
                          self.products_context(catalog, search))
        return self.render_products(request, catalog, search)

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
