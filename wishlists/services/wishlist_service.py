from django.db.models import Exists, OuterRef, Subquery, Value

from carts.exceptions import ProductNotAvailableException
from common.dates import shop_today
from products.exceptions import ProductNotFoundException
from products.models import Product
from wishlists.exceptions import WishlistFullException
from wishlists.models import WishlistItem

# Guards against abuse; far above what a shopper saves.
WISHLIST_LIMIT = 200


class WishlistService:
    """
    A user's saved products. Imports only models, so ProductService can use the query expressions
    below without an import cycle.
    """
    model = WishlistItem

    def in_wishlist_expression(self, user):
        """For annotating a Product queryset: whether ``user`` saved each product (False for guests)."""
        if not getattr(user, "is_authenticated", False):
            return Value(False)
        return Exists(self.model.objects.filter(user=user, product=OuterRef("pk")))

    def added_at_expression(self, user):
        """For annotating a Product queryset: when ``user`` saved each product, or None."""
        return Subquery(self.model.objects.filter(user=user, product=OuterRef("pk")).values("created_at")[:1])

    def is_saved(self, user, product) -> bool:
        if not getattr(user, "is_authenticated", False):
            return False
        return self.model.objects.filter(user=user, product=product).exists()

    def add(self, user, product_code):
        """
        Save the product; returns ``(item, created)``. Saving again changes nothing. Refuses unknown
        products (PRODUCT_NOT_FOUND), ones that can't be sold now (PRODUCT_NOT_AVAILABLE) and a full
        wishlist (WISHLIST_FULL). Out-of-stock products can be saved.
        """
        product = Product.objects.filter(code=product_code).first()
        if product is None:
            raise ProductNotFoundException(message=f"Product Not Found with code: '{product_code}'")
        existing = self.model.objects.filter(user=user, product=product).first()
        if existing is not None:
            return existing, False
        if not self._is_visible(product):
            raise ProductNotAvailableException(message=f"Product '{product_code}' is not available.")
        if self.model.objects.filter(user=user).count() >= WISHLIST_LIMIT:
            raise WishlistFullException()
        item, created = self.model.objects.get_or_create(user=user, product=product)
        return item, created

    def remove(self, user, product_code):
        """Unsave the product. Nothing happens when it wasn't saved."""
        self.model.objects.filter(user=user, product__code=product_code).delete()

    @staticmethod
    def _is_visible(product):
        """Active and inside its validity window: the product list's rule."""
        today = shop_today()
        if not product.is_active or product.valid_from is None or product.valid_until is None:
            return False
        return product.valid_from <= today <= product.valid_until
