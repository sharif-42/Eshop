from django.core.paginator import Paginator
from django.db.models import Q

from catalogs.models import Catalog
from common.dates import shop_today
from products.models import Product
from promotions.models import Promotion
from promotions.services import PromotionService
from rest_utils.fields import product_images_prefetch

PAGE_SIZE = 20


class PromotionStatus:
    """Where a promotion stands today: switched off, waiting for its first day, running, or past its last day."""

    LIVE, SCHEDULED, ENDED, OFF = "live", "scheduled", "ended", "off"
    LABELS = {LIVE: "Live", SCHEDULED: "Scheduled", ENDED: "Ended", OFF: "Off"}
    # The dashboard's existing status colours.
    CSS = {LIVE: "active", SCHEDULED: "scheduled", ENDED: "ended", OFF: "off"}

    @classmethod
    def of(cls, promotion, today) -> str:
        if not promotion.is_active:
            return cls.OFF
        if promotion.starts_at > today:
            return cls.SCHEDULED
        if promotion.ends_at is not None and promotion.ends_at < today:
            return cls.ENDED
        return cls.LIVE


class PromotionQueries:
    """What the dashboard reads about promotions: the list (with each one's status) and the link pickers."""

    model = Promotion
    service_class = PromotionService

    def list_promotions(self, page=1):
        """
        A page of every promotion, the storefront's order (sort_order, newest). Each gets ``status``,
        ``status_label``, ``status_css``, ``is_shown`` (the one the shop shows now) and ``target_hidden``
        (live, but its catalog or product isn't in the shop, so it can't show).
        """
        today = shop_today()
        service = self.service_class()
        live_ids = set(service.live(today).values_list("pk", flat=True))
        current = service.current(today)
        promotions = self.model.objects.select_related("catalog", "product").order_by(
            "sort_order", "-created_at", "-id")
        page = Paginator(promotions, PAGE_SIZE).get_page(page)
        for promotion in page:
            promotion.status = PromotionStatus.of(promotion, today)
            promotion.status_label = PromotionStatus.LABELS[promotion.status]
            promotion.status_css = PromotionStatus.CSS[promotion.status]
            promotion.is_shown = current is not None and promotion.pk == current.pk
            promotion.target_hidden = promotion.status == PromotionStatus.LIVE and promotion.pk not in live_ids
        return page

    def find_promotion(self, code) -> Promotion | None:
        return (self.model.objects.select_related("catalog", "product", "created_by", "updated_by")
                .filter(code=code).first())

    @staticmethod
    def catalogs():
        """Catalogs to link to, active first, inactive ones included (so an edited promotion keeps its pick)."""
        return Catalog.objects.order_by("-is_active", "sort_order", "name", "id")

    @staticmethod
    def find_product(code) -> Product | None:
        return Product.objects.filter(code=code).first() if code else None

    @staticmethod
    def products_to_link(search, exclude=None, limit=8):
        """Up to ``limit`` products matching ``search`` (name or code), leaving out ``exclude``."""
        if not search:
            return []
        products = Product.objects.filter(Q(name__icontains=search) | Q(code__icontains=search))
        if exclude is not None:
            products = products.exclude(pk=exclude.pk)
        return list(products.prefetch_related(product_images_prefetch()).order_by("name", "id")[:limit])
