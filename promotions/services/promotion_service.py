from django.db.models import Q

from catalogs.models import Catalog
from common.dates import shop_today
from products.models import Product
from products.services import ProductService
from promotions.models import Promotion


class PromotionService:
    model = Promotion

    @staticmethod
    def runs_on_q(day) -> Q:
        """Promotions switched on whose days include ``day`` (an empty end runs on)."""
        return Q(is_active=True, starts_at__lte=day) & (Q(ends_at__isnull=True) | Q(ends_at__gte=day))

    @staticmethod
    def target_shown_q(day) -> Q:
        """Promotions whose catalog is active, or whose product the shop shows on ``day`` (as the product list)."""
        return (Q(catalog__in=Catalog.objects.filter(is_active=True))
                | Q(product__in=Product.objects.filter(ProductService.on_sale_q(day))))

    def live(self, day=None):
        """Every promotion that could show on ``day`` (default: the shop's today), first one first."""
        day = day or shop_today()
        return (self.model.objects.filter(self.runs_on_q(day)).filter(self.target_shown_q(day))
                .select_related("catalog", "product").order_by("sort_order", "-created_at", "-id"))

    def current(self, day=None) -> Promotion | None:
        """The promotion the storefront shows: the first live one by sort_order, then newest; None when none."""
        return self.live(day).first()

    # --- staff edits (dashboard) ---------------------------------------------------------------

    def create_promotion(self, data, user) -> Promotion:
        """Create a promotion from form ``data`` (model fields). The code is generated."""
        data.pop("code", None)
        data["image"] = data.get("image") or ""
        promotion = self.model(**data, created_by=user, updated_by=user)
        promotion.save()
        return promotion

    @staticmethod
    def update_promotion(promotion, data, user) -> Promotion:
        """
        Change the fields in ``data``. ``image``: a file replaces the image, ``False`` removes it and
        ``None`` keeps it (as a ClearableFileInput gives). The old file is deleted after commit
        (promotions.signals).
        """
        data.pop("code", None)
        image = data.pop("image", None)
        if image is not None:
            promotion.image = image or ""
        for field, value in data.items():
            setattr(promotion, field, value)
        promotion.updated_by = user
        promotion.save()
        return promotion

    @staticmethod
    def set_active(promotion, active, user) -> Promotion:
        """Turn the promotion on or off; it is never deleted from the dashboard."""
        promotion.is_active = active
        promotion.updated_by = user
        promotion.save()
        return promotion
