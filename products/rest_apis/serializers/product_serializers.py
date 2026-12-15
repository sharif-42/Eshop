from rest_framework import serializers

from inventory.services import StockService
from products.constants import SEARCH_MAX_LENGTH, ProductOrdering
from products.models import Product
from reviews.rest_apis.serializers import MyReviewSerializer
from rest_utils.fields import format_price, product_images


def format_rating(average):
    """An average rating as the API shows it: a number with one decimal, or None."""
    return None if average is None else round(float(average), 1)


class StockFieldsMixin(serializers.Serializer):
    """`in_stock` and `stock_left` of a product (all active variants) or a variant. Reads the low-stock threshold once per response."""
    in_stock = serializers.SerializerMethodField(help_text="Can be ordered now (untracked and pre-order products always can).")
    stock_left = serializers.SerializerMethodField(
        help_text="Units left when stock is low (1 to the shop's threshold); null otherwise.",
    )

    def _low_stock_threshold(self):
        root = self.root
        if not hasattr(root, "_cached_low_stock_threshold"):
            root._cached_low_stock_threshold = StockService().get_low_stock_threshold()
        return root._cached_low_stock_threshold

    def get_in_stock(self, obj):
        return StockService().in_stock(obj)

    def get_stock_left(self, obj):
        return StockService().stock_left(obj, self._low_stock_threshold())


class ProductListQuerySerializer(serializers.Serializer):
    """Validates the product list's query params: search, catalog filter, price range and ordering."""
    search = serializers.CharField(
        required=False, allow_blank=True, max_length=SEARCH_MAX_LENGTH,
        help_text="Text matched in name, short description or code (case-insensitive, partial words).",
    )
    catalog = serializers.CharField(required=False, allow_blank=True, help_text="Comma-separated catalog codes.")
    min_price = serializers.DecimalField(max_digits=12, decimal_places=5, min_value=0, required=False)
    max_price = serializers.DecimalField(max_digits=12, decimal_places=5, min_value=0, required=False)
    ordering = serializers.ChoiceField(choices=ProductOrdering.choices, required=False)

    def validate_catalog(self, value):
        return [code.strip() for code in value.split(",") if code.strip()]

    def validate(self, attrs):
        low, high = attrs.get("min_price"), attrs.get("max_price")
        if low is not None and high is not None and low > high:
            raise serializers.ValidationError({"min_price": ["Must not be more than max_price."]})
        return attrs

    def to_service_kwargs(self):
        """The validated params as ``ProductService.get_active_product_list`` keyword arguments."""
        data = self.validated_data
        return {
            "search": data.get("search"),
            "catalogs": data.get("catalog"),
            "min_price": data.get("min_price"),
            "max_price": data.get("max_price"),
            "ordering": data.get("ordering"),
        }


class ProductListSerializer(StockFieldsMixin, serializers.ModelSerializer):
    """A product's summary fields; also nested in cart items and extended by the catalog product list."""
    images = serializers.SerializerMethodField(
        help_text="All images in order: [{url, alt, option}]; the first is the main image. option is {name, value} or null.",
    )

    class Meta:
        model = Product
        fields = [
            'code',
            'name',
            'is_active',
            'short_description',
            'pre_order',
            'in_stock',
            'stock_left',
            'images',
        ]

    def get_images(self, obj):
        return product_images(obj, self.context.get("request"))


class ProductListItemSerializer(ProductListSerializer):
    """
    An item of the product list (and wishlist): the summary plus price, rating and wishlist flag.
    Expects the annotations of ProductService.get_active_product_list.
    """
    price = serializers.SerializerMethodField(help_text="Current price: a running sale price, otherwise the default price.")
    average_rating = serializers.SerializerMethodField(help_text="Average of visible reviews, 1 decimal; null with none.")
    review_count = serializers.IntegerField(read_only=True, help_text="Visible reviews.")
    in_wishlist = serializers.BooleanField(read_only=True, help_text="Saved by the logged-in user; false for guests.")
    has_variants = serializers.BooleanField(read_only=True, help_text="Has options to choose (e.g. size) before adding to the cart.")

    class Meta(ProductListSerializer.Meta):
        fields = ProductListSerializer.Meta.fields + ['price', 'average_rating', 'review_count', 'in_wishlist', 'has_variants']

    def get_price(self, obj):
        return format_price(obj.current_price)

    def get_average_rating(self, obj):
        return format_rating(obj.average_rating)


class VariantSerializer(StockFieldsMixin, serializers.Serializer):
    """An active variant of a product. Expects ``options`` set by VariantService.get_active_variants."""
    code = serializers.CharField(read_only=True, help_text="Send as variant_code when adding to the cart.")
    name = serializers.CharField(read_only=True, help_text='e.g. "M / Red"; empty for a product without options.')
    options = serializers.DictField(child=serializers.CharField(), read_only=True,
                                    help_text='{option name: value}, e.g. {"Size": "M", "Colour": "Red"}.')


class ProductDetailsSerializer(StockFieldsMixin, serializers.ModelSerializer):
    """
    Expects in the context: ``price`` (current price, Decimal), ``catalogs`` (active catalogs it is
    in), ``options`` and ``variants`` (VariantService), ``rating`` (ReviewService.get_rating_summary),
    ``in_wishlist``, ``my_review`` (Review or None) and ``can_review``.
    """
    images = serializers.SerializerMethodField(
        help_text="All images in order: [{url, alt, option}]; the first is the main image. option is {name, value} or null.",
    )
    has_variants = serializers.SerializerMethodField(help_text="Has options to choose before adding to the cart.")
    options = serializers.SerializerMethodField(
        help_text='Attributes to choose, in order: [{name, values: [...], swatches: {value: "#RRGGBB"}}]; [] without.',
    )
    variants = serializers.SerializerMethodField(help_text="Active variants in order: [{code, name, options, in_stock, stock_left}].")
    price = serializers.SerializerMethodField(help_text="Current price: a running sale price, otherwise the default price.")
    catalogs = serializers.SerializerMethodField(help_text="Active catalogs the product is in, in catalog order: [{code, name}].")
    average_rating = serializers.SerializerMethodField(help_text="Average of visible reviews, 1 decimal; null with none.")
    review_count = serializers.SerializerMethodField(help_text="Visible reviews.")
    rating_breakdown = serializers.SerializerMethodField(help_text='Visible reviews per star: {"5": n, ..., "1": n}.')
    in_wishlist = serializers.SerializerMethodField(help_text="Saved by the logged-in user; false for guests.")
    my_review = serializers.SerializerMethodField(help_text="The logged-in user's own review, or null.")
    can_review = serializers.SerializerMethodField(help_text="Logged in, has received the product, not reviewed yet.")

    class Meta:
        model = Product
        fields = [
            'code',
            'name',
            'is_active',
            'short_description',
            'long_description',
            'valid_from',
            'valid_until',
            'pre_order',
            'in_stock',
            'stock_left',
            'images',
            'has_variants',
            'options',
            'variants',
            'price',
            'catalogs',
            'average_rating',
            'review_count',
            'rating_breakdown',
            'in_wishlist',
            'my_review',
            'can_review',
        ]

    def get_images(self, obj):
        return product_images(obj, self.context.get("request"))

    def get_price(self, obj):
        return format_price(self.context["price"])

    def get_has_variants(self, obj):
        return bool(self.context["options"])

    def get_options(self, obj):
        return self.context["options"]

    def get_variants(self, obj):
        return VariantSerializer(self.context["variants"], many=True, context=self.context).data

    def get_catalogs(self, obj):
        return [{"code": catalog.code, "name": catalog.name} for catalog in self.context["catalogs"]]

    def get_average_rating(self, obj):
        return format_rating(self.context["rating"]["average"])

    def get_review_count(self, obj):
        return self.context["rating"]["count"]

    def get_rating_breakdown(self, obj):
        return self.context["rating"]["breakdown"]

    def get_in_wishlist(self, obj):
        return self.context["in_wishlist"]

    def get_my_review(self, obj):
        review = self.context["my_review"]
        return MyReviewSerializer(review).data if review else None

    def get_can_review(self, obj):
        return self.context["can_review"]
