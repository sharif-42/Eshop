from django.contrib import messages
from django.http import Http404
from django.shortcuts import redirect, render
from django.views import View

from dashboard.forms import DeliveryOptionForm
from dashboard.mixins import StaffRequiredMixin
from dashboard.services import DeliveryQueries
from orders.services import DeliveryService


class DeliveryOptionListView(StaffRequiredMixin, View):
    queries_class = DeliveryQueries

    def get(self, request):
        return render(request, "dashboard/delivery_list.html", {"options": self.queries_class().list_options()})


class DeliveryOptionCreateView(StaffRequiredMixin, View):
    template_name = "dashboard/delivery_form.html"
    service_class = DeliveryService

    def get(self, request):
        return render(request, self.template_name, {"form": DeliveryOptionForm(initial={"is_active": True})})

    def post(self, request):
        form = DeliveryOptionForm(request.POST)
        if not form.is_valid():
            return render(request, self.template_name, {"form": form})
        option = self.service_class().create_option(form.cleaned_data, request.user)
        messages.success(request, f"Created {option.name}.")
        return redirect("dashboard:delivery-list")


class DeliveryOptionDetailView(StaffRequiredMixin, View):
    template_name = "dashboard/delivery_form.html"
    queries_class = DeliveryQueries
    service_class = DeliveryService

    def load_option(self, code):
        option = self.queries_class().find_option(code)
        if option is None:
            raise Http404("No such delivery option.")
        return option

    def get(self, request, code):
        option = self.load_option(code)
        return render(request, self.template_name, {"form": DeliveryOptionForm(instance=option), "option": option})

    def post(self, request, code):
        option = self.load_option(code)
        form = DeliveryOptionForm(request.POST, instance=option)
        if not form.is_valid():
            return render(request, self.template_name, {"form": form, "option": option})
        self.service_class.update_option(option, form.cleaned_data, request.user)
        messages.success(request, f"Saved {option.name}.")
        return redirect("dashboard:delivery-list")
