from django.contrib import messages
from django.http import Http404
from django.shortcuts import redirect, render
from django.views import View

from dashboard.forms import OrderStatusForm
from dashboard.htmx import is_htmx
from dashboard.mixins import StaffRequiredMixin
from dashboard.services import OrderQueries
from orders.constants import OrderStatus
from orders.exceptions import InvalidStatusChangeException
from orders.services import OrderService

# What each move is called on its button and in the confirmation message.
MOVES = {
    OrderStatus.CONFIRMED: ("Confirm order", "Confirmed"),
    OrderStatus.SHIPPED: ("Mark shipped", "Marked shipped"),
    OrderStatus.DELIVERED: ("Mark delivered", "Marked delivered"),
    OrderStatus.CANCELLED: ("Cancel order", "Cancelled"),
}


class OrderListView(StaffRequiredMixin, View):
    queries_class = OrderQueries

    def get(self, request):
        filters = {"search": request.GET.get("search", "").strip(), "status": request.GET.get("status", "")}
        queries = self.queries_class()
        context = {"page": queries.list_orders(**filters, page=request.GET.get("page", 1)), "filters": filters,
                   "filtered": any(filters.values())}
        if is_htmx(request):
            return render(request, "dashboard/partials/order_table.html", context)
        context |= {"summary": queries.summary(), "statuses": OrderStatus.choices}
        return render(request, "dashboard/order_list.html", context)


class OrderPageMixin(StaffRequiredMixin):
    queries_class = OrderQueries
    service_class = OrderService

    def load_order(self, uuid):
        order = self.queries_class().find_order(uuid)
        if order is None:
            raise Http404("No such order.")
        return order

    def page(self, request, order, failed_form=None):
        queries = self.queries_class()
        moves = []
        for status in queries.next_statuses(order):
            form = failed_form if failed_form is not None and failed_form.status == status else \
                OrderStatusForm(status=status, prefix=status)
            label, _ = MOVES[status]
            moves.append({"status": status, "label": label, "form": form})
        items = queries.items(order)
        return render(request, "dashboard/order_detail.html", {
            "order": order, "items": items, "profit": queries.profit(order, items), "timeline": queries.timeline(order), "moves": moves,
            "open_dialog": failed_form.status if failed_form is not None else "",
        })


class OrderDetailView(OrderPageMixin, View):
    def get(self, request, uuid):
        return self.page(request, self.load_order(uuid))


class OrderStatusView(OrderPageMixin, View):
    """One move from the order page's dialogs, through OrderService.change_status."""

    def post(self, request, uuid, status):
        order = self.load_order(uuid)
        if status not in MOVES:
            raise Http404("No such step.")
        form = OrderStatusForm(request.POST, status=status, prefix=status)
        if not form.is_valid():
            return self.page(request, order, failed_form=form)
        data = form.cleaned_data
        try:
            self.service_class().change_status(
                order, status, request.user, note=data["note"],
                courier_name=data.get("courier_name", ""), tracking_number=data.get("tracking_number", ""))
        except InvalidStatusChangeException:
            current = self.load_order(uuid)  # someone else moved it since the page was loaded
            messages.error(request, f"Not saved: the order is {current.get_status_display().lower()} now, "
                                    f"so it can't be {MOVES[status][1].lower()}.")
        else:
            messages.success(request, f"{MOVES[status][1]}. The customer gets an SMS.")
        return redirect("dashboard:order-detail", uuid=order.uuid)
