from django.contrib import messages
from django.http import Http404
from django.shortcuts import redirect, render
from django.views import View

from dashboard.htmx import is_htmx
from dashboard.mixins import StaffRequiredMixin
from dashboard.services import ReviewQueries
from dashboard.services.review_queries import ReviewVisibility
from reviews.services import ReviewService


class ReviewListView(StaffRequiredMixin, View):
    queries_class = ReviewQueries

    def get(self, request):
        filters = {key: request.GET.get(key, "").strip() for key in ("search", "status", "rating")}
        context = {"page": self.queries_class().list_reviews(**filters, page=request.GET.get("page", 1)),
                   "filters": filters, "filtered": any(filters.values()),
                   "statuses": ReviewVisibility.LABELS.items(), "ratings": ["5", "4", "3", "2", "1"]}
        template = "dashboard/partials/review_table.html" if is_htmx(request) else "dashboard/review_list.html"
        return render(request, template, context)


class ReviewVisibilityView(StaffRequiredMixin, View):
    """POST ``hidden`` = "1" (with an optional ``reason``) to hide, anything else to show again."""

    queries_class = ReviewQueries
    service_class = ReviewService

    def post(self, request, pk):
        queries = self.queries_class()
        if queries.find_review(pk) is None:
            raise Http404("No such review.")
        hidden = request.POST.get("hidden") == "1"
        self.service_class().set_hidden(queries.matching(pk), hidden, request.POST.get("reason", "").strip()[:255])
        review = queries.find_review(pk)
        if is_htmx(request):
            return render(request, "dashboard/partials/review_row.html", {"review": review})
        messages.success(request, "Review hidden." if hidden else "Review visible again.")
        return redirect("dashboard:review-list")
