from django.contrib import messages
from django.http import Http404
from django.shortcuts import redirect, render
from django.views import View

from dashboard.htmx import is_htmx
from dashboard.mixins import StaffRequiredMixin
from dashboard.services import CustomerQueries, OrderQueries
from dashboard.services.customer_queries import CustomerStatus
from users.exceptions import CannotBlockStaffException
from users.services import UserService


class CustomerListView(StaffRequiredMixin, View):
    queries_class = CustomerQueries

    def get(self, request):
        filters = {"search": request.GET.get("search", "").strip(), "status": request.GET.get("status", "")}
        context = {"page": self.queries_class().list_customers(**filters, page=request.GET.get("page", 1)),
                   "filters": filters, "filtered": any(filters.values()), "statuses": CustomerStatus.LABELS.items()}
        template = "dashboard/partials/customer_table.html" if is_htmx(request) else "dashboard/customer_list.html"
        return render(request, template, context)


class CustomerPageMixin(StaffRequiredMixin):
    queries_class = CustomerQueries

    def load_customer(self, pk):
        customer = self.queries_class().find_customer(pk)
        if customer is None:
            raise Http404("No such customer.")
        return customer


class CustomerDetailView(CustomerPageMixin, View):
    def get(self, request, pk):
        customer = self.load_customer(pk)
        queries = self.queries_class()
        return render(request, "dashboard/customer_detail.html", {
            "customer": customer,
            "address": queries.address(customer),
            "spent": queries.spent(customer),
            "orders": OrderQueries().list_orders(user=customer),  # the latest page; the rest in Orders
            "reviews": queries.reviews(customer),
            "login_attempts": queries.login_attempts(customer),
        })


class CustomerBlockView(CustomerPageMixin, View):
    """POST ``blocked`` = "1" to block, anything else to unblock."""

    service_class = UserService

    def post(self, request, pk):
        customer = self.load_customer(pk)
        blocked = request.POST.get("blocked") == "1"
        try:
            self.service_class.set_blocked(customer, blocked)
        except CannotBlockStaffException as error:
            messages.error(request, str(error.default_detail))
        else:
            messages.success(request, f"Blocked {customer.get_full_name() or customer.phone_number}. They can't log in "
                                      "or use the shop until unblocked." if blocked else
                             f"Unblocked {customer.get_full_name() or customer.phone_number}.")
        return redirect("dashboard:customer-detail", pk=customer.pk)
