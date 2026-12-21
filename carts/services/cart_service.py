from datetime import timedelta
from decimal import Decimal
from uuid import UUID

from django.db import transaction
from django.utils import timezone

from carts.exceptions import (
    CartItemNotFoundException,
    CartNotFoundException,
    ProductNotAvailableException,
    VariantNotFoundException,
    VariantRequiredException,
)
from carts.models import Cart, CartItem
from common.dates import shop_today
from inventory.exceptions import InsufficientStockException
from inventory.services import StockService
from inventory.services.stock_service import insufficient_stock_details
from prices.services import PriceService
from products.models import Product, ProductVariant
from rest_utils.fields import product_images_prefetch
from products.services import ProductService

# Guest carts untouched for this many days are treated as gone and removed by cleanup.
CART_EXPIRY_DAYS = 30


class CartService:
    model = Cart
    price_service_class = PriceService
    product_service_class = ProductService
    stock_service_class = StockService

    # ---- finding the cart -------------------------------------------------

    def get_cart(self, user, token=None, create=False):
        """
        Return the cart for this request.

        - Logged-in user: their cart (created on first use). A live guest cart named by
          ``token`` is merged into it; any other token is ignored.
        - Guest with ``token``: that live guest cart. If none: a new cart when ``create``,
          otherwise ``CartNotFoundException``.
        - Guest without token: a new cart when ``create``, otherwise ``None`` (empty cart).
        """
        if user is not None and user.is_authenticated:
            return self._get_user_cart(user, token)

        if token:
            cart = self._get_live_guest_cart(token)
            if cart is not None:
                return cart
            if not create:
                raise CartNotFoundException()

        if create:
            return self.model.objects.create()
        return None

    def find_guest_cart(self, token):
        """The live guest cart for ``token`` (guest checkout), or ``None``: never creates or merges."""
        return self._get_live_guest_cart(token)

    def _get_user_cart(self, user, token):
        cart, _ = self.model.objects.get_or_create(user=user)
        guest_cart = self._get_live_guest_cart(token)
        if guest_cart is not None:
            self.merge(guest_cart, cart)
        return cart

    def _get_live_guest_cart(self, token):
        """The unexpired guest cart for ``token``, or ``None`` (also for malformed tokens)."""
        if not token:
            return None
        try:
            token = UUID(str(token))
        except ValueError:
            return None
        return self.model.objects.filter(
            token=token, user__isnull=True, updated_at__gte=self._expiry_cutoff()
        ).first()

    @staticmethod
    def _expiry_cutoff():
        return timezone.now() - timedelta(days=CART_EXPIRY_DAYS)

    # ---- changing the cart ------------------------------------------------

    @transaction.atomic
    def merge(self, guest_cart, user_cart):
        """
        Move every guest item into ``user_cart``; for a variant in both, keep the larger
        quantity. The guest cart is deleted, so its token stops working.
        """
        # Lock both carts (user first, matching _get_user_cart) so a guest add can't slip in
        # between reading the guest items and deleting the guest cart.
        self._lock(user_cart)
        if self._lock(guest_cart) is None:
            return  # already merged by a concurrent request
        existing = {item.variant_id: item for item in user_cart.items.all()}
        for guest_item in guest_cart.items.all():
            item = existing.get(guest_item.variant_id)
            if item is None:
                guest_item.cart = user_cart
                guest_item.save(update_fields=["cart"])
                continue
            if guest_item.quantity > item.quantity:
                item.quantity = guest_item.quantity
                item.save(update_fields=["quantity"])
        guest_cart.delete()
        self._touch(user_cart)

    def get_available_variant(self, variant_code=None, product_code=None):
        """
        The variant to add, if it can be added to a cart right now. Named by ``variant_code``, or by
        ``product_code`` for a product without options (its default variant).
        """
        if variant_code:
            variant = ProductVariant.objects.select_related("product").filter(code=variant_code).first()
            if variant is None:
                raise VariantNotFoundException(message=f"Product option '{variant_code}' not found.")
            product = variant.product
        else:
            product = self.product_service_class().get_product_by_code(code=product_code)
            variant = ProductVariant.objects.filter(product=product, is_default=True, is_active=True).first()
            if variant is None and product.product_attributes.exists():
                raise VariantRequiredException(message=f"Choose the options of '{product.code}' first.")
            if variant is None:  # no options but no usable variant either: nothing to sell
                raise ProductNotAvailableException(message=f"Product '{product.code}' is not available.")
            variant.product = product
        if not (self._is_available(product, shop_today()) and variant.is_active):
            raise ProductNotAvailableException(message=f"Product '{variant.code}' is not available.")
        return variant

    @transaction.atomic
    def add_item(self, cart, variant, quantity):
        """Add ``quantity`` of ``variant``; if it is already in the cart, increase its quantity."""
        # Locking the cart row serialises concurrent changes, so no increment is lost.
        self._lock(cart)
        item = cart.items.filter(variant=variant).first()
        self._check_stock(variant, quantity + (item.quantity if item else 0))
        if item is None:
            CartItem.objects.create(cart=cart, variant=variant, quantity=quantity)
        else:
            item.quantity += quantity
            item.save(update_fields=["quantity"])
        self._touch(cart)

    def update_item(self, cart, variant_code, quantity):
        """Set the quantity of a variant already in the cart."""
        item = self._get_item(cart, variant_code)
        self._check_stock(item.variant, quantity)
        item.quantity = quantity
        item.save(update_fields=["quantity"])
        self._touch(cart)

    def remove_item(self, cart, variant_code):
        self._get_item(cart, variant_code).delete()
        self._touch(cart)

    def clear(self, cart):
        """Remove all items; the cart itself (and its token) stays."""
        cart.items.all().delete()
        self._touch(cart)

    def _check_stock(self, variant, quantity):
        """Refuse a cart quantity above what can be ordered; the error says how many can."""
        available = self.stock_service_class().orderable_quantity(variant)
        if available is not None and quantity > available:
            raise InsufficientStockException(
                message=f"Only {available} of '{variant.code}' available.",
                errors=insufficient_stock_details(variant, available),
            )

    def _get_item(self, cart, variant_code):
        """The cart line for ``variant_code`` (for a product without options, that's the product code)."""
        item = cart.items.select_related("variant__product").filter(variant__code=variant_code).first()
        if item is None:
            raise CartItemNotFoundException(message=f"Product '{variant_code}' is not in the cart.")
        return item

    def _lock(self, cart):
        """Lock the cart row until the transaction ends; ``None`` if it no longer exists."""
        return self.model.objects.select_for_update().filter(pk=cart.pk).first()

    @staticmethod
    def _touch(cart):
        cart.save(update_fields=["updated_at"])

    # ---- reading the cart -------------------------------------------------

    def get_cart_summary(self, cart):
        """
        The cart as plain data: items with current price, ``regular_price`` (the usual price while a
        lower set price runs, else ``None``), line total and availability, the total of available
        items, ``savings`` (what the running set prices take off the available items) and the guest
        token (``None`` for user carts).
        A fixed number of queries, however many items.
        """
        if cart is None:
            return {"cart_token": None, "items": [], "total": Decimal("0"), "savings": Decimal("0")}

        items = list(
            cart.items.select_related("product", "variant")
            .prefetch_related(product_images_prefetch("product__images"), "variant__attribute_values__attribute")
        )
        for item in items:
            item.variant.product = item.product  # one product object per line, shared by the stock checks
        prices = self.price_service_class().get_product_prices(item.product for item in items)
        stock_service = self.stock_service_class()
        self._annotate_total_stock([item.product for item in items])
        today = shop_today()

        lines = []
        total = savings = Decimal("0")
        for item in items:
            price = prices[item.product_id]
            regular_price = self.price_service_class.regular_price(price, item.product.default_price)
            line_total = price * item.quantity
            orderable = stock_service.orderable_quantity(item.variant)
            # Out of stock counts as unavailable, like an inactive product or variant.
            available = self._is_available(item.product, today) and item.variant.is_active and orderable != 0
            if available:
                total += line_total
                if regular_price is not None:
                    savings += (regular_price - price) * item.quantity
            lines.append({
                "product": item.product,
                "variant": item.variant,
                "quantity": item.quantity,
                "price": price,
                "regular_price": regular_price,
                "line_total": line_total,
                "available": available,
                # Set only when stock fell below the cart quantity: how many can still be ordered.
                "available_quantity": orderable if orderable is not None and item.quantity > orderable else None,
            })

        return {
            "cart_token": None if cart.user_id else cart.token,
            "items": lines,
            "total": total,
            "savings": savings,
        }

    def _annotate_total_stock(self, products):
        """Set ``total_stock`` on the products (for their in_stock field) in one query."""
        ids = {product.pk for product in products}
        totals = dict(
            Product.objects.filter(pk__in=ids)
            .annotate(total=self.stock_service_class.total_stock_expression()).values_list("pk", "total")
        )
        for product in products:
            product.total_stock = totals.get(product.pk)

    @staticmethod
    def _is_available(product, today):
        """Same rule as the catalog: active and inside its days."""
        return product.is_active and product.valid_from <= today <= product.valid_until

    # ---- cleanup ----------------------------------------------------------

    def delete_expired_guest_carts(self) -> int:
        """Delete guest carts untouched for ``CART_EXPIRY_DAYS``; return how many were deleted."""
        expired = self.model.objects.filter(user__isnull=True, updated_at__lt=self._expiry_cutoff())
        _, deleted = expired.delete()
        return deleted.get(self.model._meta.label, 0)
