from django.contrib import messages
from django.core.exceptions import ValidationError
from django.http import Http404, QueryDict
from django.shortcuts import redirect, render
from django.urls import reverse
from django.views import View

from dashboard.forms import StockChangeForm, StockSettingsForm
from dashboard.htmx import hx_redirect, is_htmx
from dashboard.mixins import StaffRequiredMixin
from dashboard.services import StockQueries
from dashboard.services.stock_queries import VariantStockLevel
from inventory.constants import StockReason
from inventory.services import StockService


def stock_form(variant, data=None):
    return StockChangeForm(data, variant=variant, prefix=f"stock-{variant.pk}", initial={"reason": "restock", "direction": "add"})


class StockOverviewView(StaffRequiredMixin, View):
    queries_class = StockQueries

    def get(self, request):
        return self.show(request)

    def show(self, request, failed_form=None, settings_form=None):
        filters = {"search": request.GET.get("search", "").strip(), "level": request.GET.get("level", "")}
        queries = self.queries_class()
        page = queries.list_variants(**filters, page=request.GET.get("page", 1))
        for variant in page:
            matches = failed_form is not None and failed_form.variant.pk == variant.pk
            variant.stock_form = failed_form if matches else stock_form(variant)
        threshold = queries.low_stock_threshold()
        context = {"page": page, "filters": filters, "filtered": any(filters.values()),
                   "low_stock_threshold": threshold, "back": request.GET.urlencode(),
                   "open_dialog": failed_form.prefix if failed_form is not None else ""}
        if is_htmx(request) and failed_form is None:
            return render(request, "dashboard/partials/stock_table.html", context)
        context |= {"summary": queries.summary(), "levels": VariantStockLevel.LABELS.items(),
                    "settings_form": settings_form or StockSettingsForm(initial={"low_stock_threshold": threshold})}
        return render(request, "dashboard/stock_overview.html", context)


class StockOverviewChangeView(StaffRequiredMixin, View):
    """The overview's "Change stock" dialog, with the product page's rules (StockService.record)."""

    queries_class = StockQueries
    service_class = StockService

    def post(self, request, variant_code):
        variant = self.queries_class.find_variant(variant_code)
        if variant is None or not variant.product.track_stock:
            raise Http404("No such variant.")
        # Back to the list as it was: the filters and page come along as a query string.
        back = f"{reverse('dashboard:stock')}?{QueryDict(request.POST.get('back', '')).urlencode()}"
        form = stock_form(variant, request.POST)
        if not form.is_valid():
            if is_htmx(request):
                return render(request, "dashboard/includes/stock_dialog.html",
                              {"variant": variant, "form": form, "back": request.POST.get("back", ""), "show": True})
            messages.error(request, f"Stock not changed: {' '.join(form.errors.get('change', []))}")
            return redirect(back)
        data = form.cleaned_data
        self.service_class().record(variant, data["change"], data["reason"], note=data["note"], user=request.user)
        variant.refresh_from_db(fields=["stock"])
        messages.success(request, f"{variant.product.name}{f' · {variant.name}' if variant.name else ''}: "
                                  f"stock is now {variant.stock}.")
        return hx_redirect(back) if is_htmx(request) else redirect(back)


class StockSettingsView(StaffRequiredMixin, View):
    service_class = StockService

    def post(self, request):
        form = StockSettingsForm(request.POST)
        if form.is_valid():
            try:
                value = self.service_class.set_low_stock_threshold(form.cleaned_data["low_stock_threshold"],
                                                                   request.user)
            except ValidationError:
                form.add_error("low_stock_threshold", "Enter 1 or more.")
            else:
                messages.success(request, f"Low-stock threshold is now {value}.")
                return redirect("dashboard:stock")
        return StockOverviewView().show(request, settings_form=form)


class StockMovementLogView(StaffRequiredMixin, View):
    queries_class = StockQueries

    def get(self, request):
        filters = {"reason": request.GET.get("reason", ""), "search": request.GET.get("search", "").strip()}
        context = {"page": self.queries_class.movements_page(**filters, page=request.GET.get("page", 1)),
                   "filters": filters, "reasons": StockReason.choices}
        template = "dashboard/partials/stock_movements.html" if is_htmx(request) else "dashboard/stock_movements.html"
        return render(request, template, context)
