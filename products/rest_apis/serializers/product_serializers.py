from rest_framework import serializers

from inventory.services import StockService
from prices.services import PriceService
from products.constants import MAX_FILTER_ATTRIBUTES, MAX_FILTER_VALUES, SEARCH_MAX_LENGTH, ProductOrdering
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


def parse_options(text):
    """
    ``"size:m,l;colour:red"`` as ``{"size": ["m", "l"], "colour": ["red"]}``, codes lower-cased and
    in the order given; an attribute named twice has its values merged. Raises ValidationError on
    malformed text or more than the allowed attributes or values.
    """
    options = {}
    for group in filter(None, (part.strip() for part in text.split(";"))):
        attribute, colon, values = group.partition(":")
        attribute = attribute.strip().lower()
        codes = [code.strip().lower() for code in values.split(",") if code.strip()]
        if not colon or not attribute or not codes:
            raise serializers.ValidationError('Use "attribute:value,value;attribute:value", e.g. "size:m,l;colour:red".')
        picked = options.setdefault(attribute, [])
        picked.extend(code for code in codes if code not in picked)
    if len(options) > MAX_FILTER_ATTRIBUTES:
        raise serializers.ValidationError(f"At most {MAX_FILTER_ATTRIBUTES} attributes.")
    if any(len(codes) > MAX_FILTER_VALUES for codes in options.values()):
        raise serializers.ValidationError(f"At most {MAX_FILTER_VALUES} values per attribute.")
    return options


class ProductListQuerySerializer(serializers.Serializer):
    """Validates the product list's query params: search, catalog, price range, options, stock and ordering."""
    search = serializers.CharField(
        required=False, allow_blank=True, max_length=SEARCH_MAX_LENGTH,
        help_text="Text matched in name, short description or code (case-insensitive, partial words).",
    )
    catalog = serializers.CharField(required=False, allow_blank=True, help_text="Comma-separated catalog codes.")
    brand = serializers.CharField(required=False, allow_blank=True, max_length=1000, help_text="Comma-separated brand codes.")
    min_price = serializers.DecimalField(max_digits=12, decimal_places=5, min_value=0, required=False)
    max_price = serializers.DecimalField(max_digits=12, decimal_places=5, min_value=0, required=False)
    options = serializers.CharField(
        required=False, allow_blank=True, max_length=1000,
        help_text='Attribute and value codes, e.g. "size:m,l;colour:red": any listed value of an attribute, '
                  'every attribute on one variant.',
    )
    in_stock = serializers.BooleanField(
        required=False, default=False,
        help_text="Only products that can be ordered now (with options: in a matching variant).",
    )
    ordering = serializers.ChoiceField(choices=ProductOrdering.choices, required=False)

    def validate_catalog(self, value):
        return [code.strip() for code in value.split(",") if code.strip()]

    def validate_brand(self, value):
        codes = [code.strip().lower() for code in value.split(",") if code.strip()]
        if len(codes) > MAX_FILTER_VALUES:
            raise serializers.ValidationError(f"At most {MAX_FILTER_VALUES} brands.")
        return codes

    def validate_options(self, value):
        return parse_options(value)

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
            "brands": data.get("brand") or None,
            "min_price": data.get("min_price"),
            "max_price": data.get("max_price"),
            "options": data.get("options") or None,
            "in_stock": data.get("in_stock", False),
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


def brand_data(brand):
    """A brand as the API shows it: {code, name}, or None."""
    return {"code": brand.code, "name": brand.name} if brand else None


class ProductListItemSerializer(ProductListSerializer):
    """
    An item of the product list (and wishlist): the summary plus price, rating and wishlist flag.
    Expects the annotations of ProductService.get_active_product_list.
    """
    price = serializers.SerializerMethodField(help_text="Current price: a running sale price, otherwise the default price.")
    regular_price = serializers.SerializerMethodField(
        help_text="The usual price, only while a lower set price (a sale) runs; null otherwise.",
    )
    average_rating = serializers.SerializerMethodField(help_text="Average of visible reviews, 1 decimal; null with none.")
    review_count = serializers.IntegerField(read_only=True, help_text="Visible reviews.")
    in_wishlist = serializers.BooleanField(read_only=True, help_text="Saved by the logged-in user; false for guests.")
    has_variants = serializers.BooleanField(read_only=True, help_text="Has options to choose (e.g. size) before adding to the cart.")
    brand = serializers.SerializerMethodField(help_text="Who makes it: {code, name}; null without one or when the brand is off.")

    class Meta(ProductListSerializer.Meta):
        fields = ProductListSerializer.Meta.fields + ['brand', 'price', 'regular_price', 'average_rating', 'review_count', 'in_wishlist', 'has_variants']

    def get_brand(self, obj):
        return brand_data(obj.brand if obj.brand_id and obj.brand.is_active else None)

    def get_price(self, obj):
        return format_price(obj.current_price)

    def get_regular_price(self, obj):
        return None if obj.regular_price is None else format_price(obj.regular_price)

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
    regular_price = serializers.SerializerMethodField(
        help_text="The usual price, only while a lower set price (a sale) runs; null otherwise.",
    )
    catalogs = serializers.SerializerMethodField(help_text="Active catalogs the product is in, in catalog order: [{code, name}].")
    brand = serializers.SerializerMethodField(help_text="Who makes it: {code, name}; null without one or when the brand is off.")
    specifications = serializers.SerializerMethodField(
        help_text='The spec sheet in order: [{group, name, value}]; group is "" for rows without a heading. [] without.',
    )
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
            'regular_price',
            'catalogs',
            'brand',
            'specifications',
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

    def get_regular_price(self, obj):
        regular = PriceService.regular_price(self.context["price"], obj.default_price)
        return None if regular is None else format_price(regular)

    def get_has_variants(self, obj):
        return bool(self.context["options"])

    def get_options(self, obj):
        return self.context["options"]

    def get_variants(self, obj):
        return VariantSerializer(self.context["variants"], many=True, context=self.context).data

    def get_specifications(self, obj):
        # Read fresh, like images: the product instance itself may come from the cache.
        return [{"group": row.group, "name": row.name, "value": row.value} for row in obj.specifications.all()]

    def get_brand(self, obj):
        return brand_data(self.context["brand"])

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


class FilterValueSerializer(serializers.Serializer):
    code = serializers.CharField(source="value.code", help_text="Send in ?options=, e.g. size:m.")
    value = serializers.CharField(source="value.value", help_text='What to show, e.g. "M".')
    swatch = serializers.SerializerMethodField(help_text="Hex colour for a colour dot; null when none.")
    count = serializers.IntegerField(help_text="Products this value would show, given the other filters.")
    selected = serializers.BooleanField(help_text="Picked in the current ?options=.")

    def get_swatch(self, obj):
        return obj["value"].swatch or None


class FilterOptionSerializer(serializers.Serializer):
    code = serializers.CharField(source="attribute.code", help_text="Send in ?options=, e.g. size.")
    name = serializers.CharField(source="attribute.name")
    values = FilterValueSerializer(many=True)


class PriceRangeSerializer(serializers.Serializer):
    min = serializers.SerializerMethodField()
    max = serializers.SerializerMethodField()

    def get_min(self, obj):
        return format_price(obj["min"])

    def get_max(self, obj):
        return format_price(obj["max"])


class FilterBrandSerializer(serializers.Serializer):
    code = serializers.CharField(source="brand.code", help_text="Send in ?brand=.")
    name = serializers.CharField(source="brand.name")
    count = serializers.IntegerField(help_text="Products this brand would show, given the other filters.")
    selected = serializers.BooleanField(help_text="Picked in the current ?brand=.")


class ProductFiltersSerializer(serializers.Serializer):
    """Shapes ``ProductService.get_filter_options``."""
    options = FilterOptionSerializer(many=True, help_text="Attributes in display order, each with its values that have products.")
    brands = FilterBrandSerializer(many=True, help_text="Active brands by name that have products in the list (or are picked).")
    price = PriceRangeSerializer(allow_null=True, help_text="Lowest and highest current price, ignoring the price filter; null when nothing matches.")
