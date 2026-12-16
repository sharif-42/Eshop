from django.core.paginator import Paginator
from django.db.models import Q

from reviews.models import Review

PAGE_SIZE = 20


class ReviewVisibility:
    VISIBLE, HIDDEN = "visible", "hidden"
    LABELS = {VISIBLE: "Visible", HIDDEN: "Hidden"}


class ReviewQueries:
    """What the dashboard reads about reviews."""

    model = Review

    def list_reviews(self, search="", status="", rating="", page=1):
        """A page of reviews, newest first, hidden ones included."""
        reviews = self.model.objects.select_related("product", "user")
        if status in ReviewVisibility.LABELS:
            reviews = reviews.filter(is_hidden=status == ReviewVisibility.HIDDEN)
        if rating in {"1", "2", "3", "4", "5"}:
            reviews = reviews.filter(rating=int(rating))
        if search:
            reviews = reviews.filter(
                Q(product__name__icontains=search) | Q(title__icontains=search) | Q(body__icontains=search)
                | Q(user__first_name__icontains=search) | Q(user__last_name__icontains=search))
        return Paginator(reviews.order_by("-created_at", "-id"), PAGE_SIZE).get_page(page)

    def find_review(self, pk) -> Review | None:
        return self.model.objects.select_related("product", "user").filter(pk=pk).first()

    def matching(self, pk):
        """The review as a queryset, which ReviewService.set_hidden takes."""
        return self.model.objects.filter(pk=pk)
