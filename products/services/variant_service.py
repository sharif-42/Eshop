from itertools import product as combinations

from django.db import transaction
from django.utils.text import slugify

from products.models import ProductAttribute, ProductVariant


def value_order(value):
    """Shop-wide display order of an attribute value: by attribute, then by value."""
    return (value.attribute.sort_order, value.attribute_id, value.sort_order, value.pk)


class VariantService:
    """The attributes a product uses, the values it offers, and the variants made from them."""
    model = ProductVariant

    # --- reading ---------------------------------------------------------------------------

    def get_options(self, product):
        """
        The product's attributes in order, each with the ``values`` it offers (strings, in order)
        and ``swatches`` ({value: "#RRGGBB"} for values that have one).
        """
        options = []
        for product_attribute in self._product_attributes(product):
            values = product_attribute.offered
            options.append({
                "name": product_attribute.attribute.name,
                "values": [value.value for value in values],
                "swatches": {value.value: value.swatch for value in values if value.swatch},
            })
        return options

    def get_active_variants(self, product):
        """The product's active variants in order, each with ``options`` ({attribute name: value})."""
        variants = list(
            self.model.objects.filter(product=product, is_active=True).prefetch_related("attribute_values__attribute")
        )
        for variant in variants:
            variant.product = product
            variant.options = self.variant_options(variant)
        return variants

    @staticmethod
    def variant_options(variant) -> dict:
        """``{attribute name: value}`` in attribute order. Uses a prefetch of ``attribute_values__attribute``."""
        values = sorted(variant.attribute_values.all(), key=value_order)
        return {value.attribute.name: value.value for value in values}

    @staticmethod
    def _product_attributes(product):
        """The product's attributes in order, each with ``offered``: its values in order."""
        product_attributes = list(
            ProductAttribute.objects.filter(product=product).select_related("attribute")
            .prefetch_related("values__attribute")
        )
        for product_attribute in product_attributes:
            product_attribute.offered = sorted(product_attribute.values.all(), key=value_order)
        return product_attributes

    # --- keeping variants in step with the attributes ----------------------------------------

    @transaction.atomic
    def sync(self, product) -> list:
        """
        Bring the variants in line with the product's attributes; call after they change.

        - No attributes: the default variant is the one active variant.
        - With attributes: the default variant, and variants whose values aren't all offered (one
          per attribute), are deactivated, and a variant (stock 0) is created for every offered
          combination that has none. A complete variant the sync turned off earlier comes back on;
          one staff turned off (``off_by_staff``) stays off.
        - Names follow the current values ("M / Red").

        Returns the variants it created.
        """
        product_attributes = self._product_attributes(product)
        variants = list(self.model.objects.filter(product=product).prefetch_related("attribute_values__attribute"))
        if not product_attributes:
            for variant in variants:
                self._set_active(variant, variant.is_default)
            return []

        offered = {value.pk: value.attribute_id for pa in product_attributes for value in pa.offered}
        attribute_ids = {pa.attribute_id for pa in product_attributes}
        existing = set()
        for variant in variants:
            value_ids = [value.pk for value in variant.attribute_values.all()]
            complete = (
                not variant.is_default
                and all(pk in offered for pk in value_ids)
                and sorted(offered[pk] for pk in value_ids) == sorted(attribute_ids)
            )
            if complete:
                existing.add(frozenset(value_ids))
                if not variant.off_by_staff:
                    self._set_active(variant, True)
            else:
                self._set_active(variant, False)
            self._set_name(variant)

        created = []
        for values in combinations(*[pa.offered for pa in product_attributes]):
            if frozenset(value.pk for value in values) not in existing:
                created.append(self._create(product, values))
        return created

    def _create(self, product, values) -> ProductVariant:
        variant = self.model(
            product=product, code=self._free_code(product, values), name=" / ".join(value.value for value in values),
        )
        variant.save()
        variant.attribute_values.set(values)
        return variant

    def _free_code(self, product, values) -> str:
        """``<product code>-<value>-<value>``, slugified; numbered if taken."""
        base = slugify(f"{product.code}-{'-'.join(value.value for value in values)}")[:120] or product.code
        code, number = base, 2
        while self.model.objects.filter(code=code).exists():
            code, number = f"{base}-{number}", number + 1
        return code

    def _set_name(self, variant):
        name = " / ".join(self.variant_options(variant).values())
        if variant.name != name:
            self.model.objects.filter(pk=variant.pk).update(name=name)
            variant.name = name

    def _set_active(self, variant, active):
        if variant.is_active != active:
            self.model.objects.filter(pk=variant.pk).update(is_active=active)
            variant.is_active = active
