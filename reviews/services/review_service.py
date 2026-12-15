from django.db.models import Avg, Count, IntegerField, OuterRef, Subquery
from django.db.models.functions import Coalesce
from django.utils import timezone

from orders.constants import OrderStatus
from orders.models import OrderItem
from products.exceptions import ProductNotFoundException
from products.models import Product
from reviews.exceptions import ReviewNotAllowedException
from reviews.models import Review


class ReviewService:
    """
    Reviews and the ratings built from them. Imports only models, so ProductService can use the
    query expressions below without an import cycle.
    """
    model = Review

    # ---- ratings ------------------------------------------------------------

    def rating_annotations(self):
        """
        For annotating a Product queryset: ``average_rating`` (None without reviews) and
        ``review_count``, over visible reviews. Subqueries, so other joins don't skew them.
        """
        visible = self.model.objects.filter(product=OuterRef("pk"), is_hidden=False).order_by().values("product")
        return {
            "average_rating": Subquery(visible.annotate(value=Avg("rating")).values("value")),
            "review_count": Coalesce(
                Subquery(visible.annotate(value=Count("pk")).values("value"), output_field=IntegerField()), 0,
            ),
        }

    def get_rating_summary(self, product):
        """``{average, count, breakdown}`` for one product's visible reviews; breakdown maps 5..1 to counts."""
        counts = dict(
            self.model.objects.filter(product=product, is_hidden=False).order_by()
            .values_list("rating").annotate(n=Count("pk"))
        )
        total = sum(counts.values())
        average = sum(rating * n for rating, n in counts.items()) / total if total else None
        return {
            "average": average,
            "count": total,
            "breakdown": {str(rating): counts.get(rating, 0) for rating in range(5, 0, -1)},
        }

    # ---- reading ------------------------------------------------------------

    def get_product(self, code) -> Product:
        """The product with ``code`` (any state: buyers may review a product that's no longer sold)."""
        product = Product.objects.filter(code=code).first()
        if product is None:
            raise ProductNotFoundException(message=f"Product Not Found with code: '{code}'")
        return product

    def get_visible_reviews(self, product):
        """The product's reviews that aren't hidden, newest first."""
        return self.model.objects.filter(product=product, is_hidden=False).select_related("user")

    def get_user_review(self, user, product):
        if not getattr(user, "is_authenticated", False):
            return None
        return self.model.objects.filter(user=user, product=product).first()

    def can_review(self, user, product) -> bool:
        """Logged in, has received the product, and hasn't reviewed it yet."""
        if not getattr(user, "is_authenticated", False):
            return False
        return self.has_received(user, product) and not self.model.objects.filter(user=user, product=product).exists()

    def has_received(self, user, product) -> bool:
        """The user has a delivered order containing the product."""
        return OrderItem.objects.filter(
            order__user=user, order__status=OrderStatus.DELIVERED, product=product,
        ).exists()

    # ---- writing ------------------------------------------------------------

    def save_review(self, user, product, *, rating, title="", body=""):
        """
        Create or replace the user's review of ``product``; returns ``(review, created)``. Only
        customers with a delivered order containing it may (REVIEW_NOT_ALLOWED otherwise). A review
        staff hid stays hidden when edited.
        """
        if not self.has_received(user, product):
            raise ReviewNotAllowedException()
        review = self.model.objects.filter(user=user, product=product).first()
        if review is None:
            review = self.model(user=user, product=product)
        else:
            review.edited_at = timezone.now()
        created = review.pk is None
        review.rating, review.title, review.body = rating, title, body
        review.full_clean()
        review.save()
        return review, created

    def delete_review(self, user, product):
        """Delete the user's review of ``product``. Nothing happens when there is none."""
        self.model.objects.filter(user=user, product=product).delete()

    def set_hidden(self, reviews, hidden, reason=""):
        """Staff: hide (with an optional reason) or show reviews. Returns how many changed."""
        return reviews.update(is_hidden=hidden, hidden_reason=reason if hidden else "")
