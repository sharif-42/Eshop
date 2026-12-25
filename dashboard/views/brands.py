from django.contrib import messages
from django.http import Http404
from django.shortcuts import redirect, render
from django.views import View

from dashboard.forms import BrandForm
from dashboard.mixins import StaffRequiredMixin
from dashboard.services import BrandQueries
from products.services import BrandService


class BrandListView(StaffRequiredMixin, View):
    queries_class = BrandQueries

    def get(self, request):
        return render(request, "dashboard/brand_list.html", {"brands": self.queries_class().list_brands()})


class BrandCreateView(StaffRequiredMixin, View):
    template_name = "dashboard/brand_form.html"
    service_class = BrandService

    def get(self, request):
        return render(request, self.template_name, {"form": BrandForm(initial={"is_active": True})})

    def post(self, request):
        form = BrandForm(request.POST)
        if not form.is_valid():
            return render(request, self.template_name, {"form": form})
        brand = self.service_class().create_brand(form.cleaned_data, request.user)
        messages.success(request, f"Created {brand.name}.")
        return redirect("dashboard:brand-list")


class BrandDetailView(StaffRequiredMixin, View):
    template_name = "dashboard/brand_form.html"
    queries_class = BrandQueries
    service_class = BrandService

    def load_brand(self, code):
        brand = self.queries_class().find_brand(code)
        if brand is None:
            raise Http404("No such brand.")
        return brand

    def get(self, request, code):
        brand = self.load_brand(code)
        return render(request, self.template_name, {"form": BrandForm(instance=brand), "brand": brand})

    def post(self, request, code):
        brand = self.load_brand(code)
        form = BrandForm(request.POST, instance=brand)
        if not form.is_valid():
            return render(request, self.template_name, {"form": form, "brand": brand})
        self.service_class.update_brand(brand, form.cleaned_data, request.user)
        messages.success(request, f"Saved {brand.name}.")
        return redirect("dashboard:brand-list")
