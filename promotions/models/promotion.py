import secrets

from django.db import models
from django.db.models import F, Q
from django.utils.translation import gettext_lazy as _

from common.images import shrink_upload
from common.models.base import BaseModel
from common.validators import IMAGE_VALIDATORS


def promotion_image_path(instance, filename):
    """Keep each promotion's image apart: promotions/<promotion code>/<file name>."""
    return f"promotions/{instance.code}/{filename}"


class Promotion(BaseModel):
    """
    A home-page promotion that links to one catalog or one product, shown from ``starts_at`` to
    ``ends_at`` (shop days, both included; no end = open-ended). The storefront shows one at a time:
    ``PromotionService.current``. ``code`` is generated on first save. Both rules are check
    constraints, which ``full_clean`` (run by every save) also checks.
    """

    title = models.CharField(max_length=80, help_text=_("Short headline."))
    text = models.CharField(max_length=160, blank=True, default="", help_text=_("One line under the headline."))
    button_label = models.CharField(max_length=30, help_text=_("Text of the button, e.g. Shop now."))
    catalog = models.ForeignKey("catalogs.Catalog", on_delete=models.PROTECT, null=True, blank=True,
                                related_name="promotions")
    product = models.ForeignKey("products.Product", on_delete=models.PROTECT, null=True, blank=True,
                                related_name="promotions")
    image = models.ImageField(upload_to=promotion_image_path, validators=IMAGE_VALIDATORS, blank=True,
                              help_text=_("JPG, PNG or WebP, at most 5 MB."))
    image_alt = models.CharField(max_length=255, blank=True, default="",
                                 help_text=_("Describes the image for screen readers and search engines."))
    starts_at = models.DateField(help_text=_("First day it shows, in the shop's day."))
    ends_at = models.DateField(null=True, blank=True, help_text=_("Last day it shows, included. Empty: no end."))
    sort_order = models.IntegerField(default=0, help_text=_("When several could show, the lowest comes first."))

    class Meta:
        ordering = ["sort_order", "-created_at", "-id"]
        constraints = [
            models.UniqueConstraint(fields=["code"], name="promotion_unique_code"),
            models.CheckConstraint(
                condition=Q(catalog__isnull=False, product__isnull=True) | Q(catalog__isnull=True, product__isnull=False),
                name="promotion_links_one_target",
                violation_error_message=_("Link to one catalog or one product."),
            ),
            models.CheckConstraint(
                condition=Q(ends_at__isnull=True) | Q(ends_at__gte=F("starts_at")),
                name="promotion_ends_after_start",
                violation_error_message=_("The last day can't be before the first day."),
            ),
        ]

    def __str__(self):
        return f"{self.code}-{self.title}"

    def save(self, *args, **kwargs):
        if not self.code:
            self.code = secrets.token_hex(5)
        if shrunk := shrink_upload(self.image):
            self.image = shrunk
        super().save(*args, **kwargs)

    @property
    def link_type(self) -> str:
        return "catalog" if self.catalog_id else "product"

    @property
    def target(self):
        return self.catalog if self.catalog_id else self.product
