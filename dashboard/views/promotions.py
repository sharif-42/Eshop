from django.contrib import messages
from django.http import Http404
from django.shortcuts import redirect, render
from django.views import View

from common.dates import NO_END_DAY, shop_today
from dashboard.forms import PromotionForm
from dashboard.htmx import is_htmx
from dashboard.mixins import StaffRequiredMixin
from dashboard.services import PromotionQueries
from promotions.services import PromotionService


class PromotionListView(StaffRequiredMixin, View):
    queries_class = PromotionQueries

    def get(self, request):
        context = {"page": self.queries_class().list_promotions(request.GET.get("page", 1))}
        template = "dashboard/partials/promotion_table.html" if is_htmx(request) else "dashboard/promotion_list.html"
        return render(request, template, context)


class PromotionFormMixin(StaffRequiredMixin):
    """
    The create and edit page. GET with ``search`` looks for products to link: htmx gets only the
    product choices (keeping the ticked one, sent as ``product``), anything else the whole page.
    """

    template_name = "dashboard/promotion_form.html"
    queries_class = PromotionQueries
    service_class = PromotionService

    def make_form(self, *args, **kwargs):
        return PromotionForm(*args, catalogs=self.queries_class.catalogs(), **kwargs)

    def product_choices(self, selected_code, search):
        """The product that is ticked (if any) and up to 8 others matching ``search``."""
        selected = self.queries_class.find_product(selected_code)
        return {"selected_product": selected, "search": search,
                "candidates": self.queries_class.products_to_link(search, exclude=selected)}

    def render_page(self, request, form, promotion=None, search=""):
        selected_code = form["product"].value() or ""
        context = {"form": form, "promotion": promotion, **self.product_choices(selected_code, search)}
        return render(request, self.template_name, context)

    def search_response(self, request, form):
        search = request.GET["search"].strip()
        if is_htmx(request):
            return render(request, "dashboard/partials/promotion_products.html",
                          self.product_choices(request.GET.get("product", ""), search))
        return self.render_page(request, form, form.instance if form.instance.pk else None, search)


class PromotionCreateView(PromotionFormMixin, View):
    def get(self, request):
        form = self.make_form(initial={"is_active": True, "starts_at": shop_today(), "ends_at": NO_END_DAY,
                                          "sort_order": 0})
        if "search" in request.GET:
            return self.search_response(request, form)
        return self.render_page(request, form)

    def post(self, request):
        form = self.make_form(request.POST, request.FILES)
        if not form.is_valid():
            return self.render_page(request, form)
        promotion = self.service_class().create_promotion(form.promotion_data(), request.user)
        messages.success(request, f"Created “{promotion.title}”.")
        return redirect("dashboard:promotion-list")


class PromotionDetailView(PromotionFormMixin, View):
    def load_promotion(self, code):
        promotion = self.queries_class().find_promotion(code)
        if promotion is None:
            raise Http404("No such promotion.")
        return promotion

    def get(self, request, code):
        promotion = self.load_promotion(code)
        form = self.make_form(instance=promotion)
        if "search" in request.GET:
            return self.search_response(request, form)
        return self.render_page(request, form, promotion)

    def post(self, request, code):
        promotion = self.load_promotion(code)
        form = self.make_form(request.POST, request.FILES, instance=promotion)
        if not form.is_valid():
            promotion.refresh_from_db()  # the header keeps the saved title and image, not the refused ones
            return self.render_page(request, form, promotion)
        self.service_class.update_promotion(promotion, form.promotion_data(), request.user)
        messages.success(request, f"Saved “{promotion.title}”.")
        return redirect("dashboard:promotion-list")


class PromotionActiveView(StaffRequiredMixin, View):
    """POST ``active=on`` or ``off``: turn a promotion on or off from the list."""

    queries_class = PromotionQueries
    service_class = PromotionService

    def post(self, request, code):
        promotion = self.queries_class().find_promotion(code)
        if promotion is None:
            raise Http404("No such promotion.")
        active = request.POST.get("active") == "on"
        self.service_class.set_active(promotion, active, request.user)
        messages.success(request, f"Turned “{promotion.title}” {'on' if active else 'off'}.")
        return redirect("dashboard:promotion-list")
