from django.db import transaction
from django.db.models import Count, Prefetch

from products.models import Attribute, AttributeValue, Product


class AttributeService:
    """The shop-wide attributes (Size, Colour...) and their values, as staff edit them."""

    model = Attribute

    def list_attributes(self):
        """Every attribute in order, with ``values`` prefetched and ``product_count`` (products using it)."""
        return self.model.objects.annotate(product_count=Count("product_attributes", distinct=True)).prefetch_related(
            Prefetch("values", queryset=AttributeValue.objects.order_by("sort_order", "id")))

    def find_attribute(self, code) -> Attribute | None:
        return self.model.objects.filter(code=code).first()

    @staticmethod
    def products_with(attribute):
        """Products using ``attribute``, by name, each with ``offered``: the names of the values it sells."""
        products = list(Product.objects.filter(product_attributes__attribute=attribute).order_by("name").prefetch_related(
            Prefetch("product_attributes__values", queryset=AttributeValue.objects.order_by("sort_order", "id"))))
        for product in products:
            picked = next(pa for pa in product.product_attributes.all() if pa.attribute_id == attribute.pk)
            product.offered = [value.value for value in picked.values.all()]
        return products

    @staticmethod
    def products_using(value, limit=3) -> list[str]:
        """Names of (up to ``limit``) products that offer ``value`` or have a variant with it."""
        products = Product.objects.filter(product_attributes__values=value) | Product.objects.filter(
            variants__attribute_values=value)
        return list(products.distinct().order_by("name").values_list("name", flat=True)[:limit])

    @staticmethod
    def is_in_use(value) -> bool:
        return value.product_attributes.exists() or value.variants.exists()

    @staticmethod
    @transaction.atomic
    def save(form, value_formset) -> Attribute:
        """Save a valid attribute form and its values formset together."""
        attribute = form.save()
        value_formset.instance = attribute
        value_formset.save()
        return attribute
