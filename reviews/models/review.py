from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import Q
from django.utils.translation import gettext_lazy as _

TITLE_MAX_LENGTH = 120
BODY_MAX_LENGTH = 2000


class Review(models.Model):
    """
    A customer's rating (1-5) of a product they received, with optional text. One per customer and
    product. Staff can hide it; hidden reviews aren't listed and don't count in the rating.
    """

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="reviews")
    product = models.ForeignKey("products.Product", on_delete=models.CASCADE, related_name="reviews")
    rating = models.PositiveSmallIntegerField(validators=[MinValueValidator(1), MaxValueValidator(5)])
    title = models.CharField(max_length=TITLE_MAX_LENGTH, blank=True, default="")
    body = models.TextField(max_length=BODY_MAX_LENGTH, blank=True, default="")
    is_hidden = models.BooleanField(default=False, help_text=_("Hidden by staff: not listed and not counted."))
    hidden_reason = models.CharField(
        max_length=255, blank=True, default="", help_text=_("Staff note; never shown to customers."),
    )
    created_at = models.DateTimeField(auto_now_add=True)
    edited_at = models.DateTimeField(null=True, blank=True, help_text=_("When the customer last changed it."))

    class Meta:
        ordering = ["-created_at", "-id"]
        constraints = [
            models.UniqueConstraint(fields=["user", "product"], name="review_unique_user_product"),
            models.CheckConstraint(condition=Q(rating__gte=1, rating__lte=5), name="review_rating_1_to_5"),
        ]
        indexes = [models.Index(fields=["product", "is_hidden"])]

    def __str__(self):
        return f"{self.product_id}: {self.rating}★ by {self.user_id}"
