from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Max

from products.models import (
    MAX_OPTIONS,
    MAX_VARIANTS,
    Product,
    ProductAttribute,
    ProductImage,
    ProductVariant,
)
from products.services.variant_service import VariantService


class ProductEditService:
    """
    Writes to products, their options, variants, images and spec sheets: the rules the dashboard and the admin share.
    Stock goes through inventory.services.StockService, prices through prices.services.PriceService.
    """

    model = Product
    variant_service_class = VariantService

    # --- specifications ----------------------------------------------------------------------

    @staticmethod
    @transaction.atomic
    def save_specifications(specification_formset) -> list:
        """Save a valid spec sheet formset (added, changed and removed rows) in one go."""
        return specification_formset.save()

    # --- product -----------------------------------------------------------------------------

    @transaction.atomic
    def create_product(self, data, user) -> Product:
        """Create a product from form ``data`` (model fields); ``Product.save`` adds its default variant."""
        product = self.model(**data, created_by=user, updated_by=user)
        product.save()
        return product

    @transaction.atomic
    def update_product(self, product, data, user) -> Product:
        """Change the fields in ``data``. The code is kept: variant codes and shop links are built from it."""
        data.pop("code", None)
        for field, value in data.items():
            setattr(product, field, value)
        product.updated_by = user
        product.save()
        return product

    # --- options and variants ----------------------------------------------------------------

    @staticmethod
    def validate_options(picks):
        """
        ``picks`` is ``[(attribute, values)]``. Raise ValidationError unless there are at most
        MAX_OPTIONS distinct attributes, each with at least one of its own values, making at most
        MAX_VARIANTS combinations.
        """
        if len(picks) > MAX_OPTIONS:
            raise ValidationError(f"A product can use at most {MAX_OPTIONS} options.")
        attribute_ids = [attribute.pk for attribute, _ in picks]
        if len(set(attribute_ids)) != len(attribute_ids):
            raise ValidationError("Each option can be used once.")
        combinations = 1
        for attribute, values in picks:
            if not values:
                raise ValidationError(f"Choose at least one value of {attribute.name}.")
            wrong = [value.value for value in values if value.attribute_id != attribute.pk]
            if wrong:
                raise ValidationError(f"Not values of {attribute.name}: {', '.join(wrong)}.")
            combinations *= len(values)
        if combinations > MAX_VARIANTS:
            raise ValidationError(
                f"These values make {combinations} combinations; a product can have at most {MAX_VARIANTS}.")

    @transaction.atomic
    def save_options(self, product, picks) -> list:
        """
        Replace the product's attributes and offered values with ``picks`` (``[(attribute, values)]``),
        then bring the variants in step. Images tagged with a value no longer offered lose the tag.
        Returns the variants created.
        """
        self.validate_options(picks)
        kept = {attribute.pk for attribute, _ in picks}
        ProductAttribute.objects.filter(product=product).exclude(attribute_id__in=kept).delete()
        offered = []
        for attribute, values in picks:
            product_attribute, _ = ProductAttribute.objects.get_or_create(product=product, attribute=attribute)
            product_attribute.values.set(values)
            offered.extend(values)
        ProductImage.objects.filter(product=product, attribute_value__isnull=False).exclude(
            attribute_value__in=offered).update(attribute_value=None)
        return self.sync_variants(product)

    def sync_variants(self, product) -> list:
        return self.variant_service_class().sync(product)

    @transaction.atomic
    def update_variant(self, variant, is_active, sort_order) -> bool:
        """
        Turn a variant on or off and set its order. Returns False when the variant ended up other than
        asked: the sync keeps the default variant of a product without options active, and keeps off a
        variant whose values aren't all offered (or the default variant of a product with options).
        """
        changes = {"is_active": is_active, "sort_order": sort_order}
        if variant.is_active != is_active:  # only an on/off choice is the staff's; a new position isn't
            changes["off_by_staff"] = not is_active
        ProductVariant.objects.filter(pk=variant.pk).update(**changes)
        self.sync_variants(variant.product)
        variant.refresh_from_db(fields=["is_active", "sort_order", "name"])
        return variant.is_active == is_active

    @staticmethod
    def inactive_variants_with_stock(product):
        """Inactive variants still holding units: staff should move or adjust them."""
        return ProductVariant.objects.filter(product=product, is_active=False, stock__gt=0)

    # --- images ------------------------------------------------------------------------------

    @transaction.atomic
    def add_images(self, product, files) -> list:
        """
        Add uploaded ``files`` after the existing images, in the order given. Each is validated
        (type, size); a ValidationError names the file and nothing is saved.
        """
        last = ProductImage.objects.filter(product=product).aggregate(last=Max("sort_order"))["last"]
        sort_order = 0 if last is None else last + 1
        images = []
        for upload in files:
            image = ProductImage(product=product, image=upload, sort_order=sort_order)
            try:
                image.full_clean()
            except ValidationError as error:
                messages = [message for field_messages in error.message_dict.values() for message in field_messages]
                raise ValidationError(f"{upload.name}: {' '.join(messages)}")
            image.save()
            images.append(image)
            sort_order += 1
        return images

    @staticmethod
    def update_image(image, alt_text, attribute_value):
        """Set the alt text and the option value the image belongs to (None: every variant)."""
        image.alt_text = alt_text
        image.attribute_value = attribute_value
        image.full_clean()
        image.save()
        return image

    @transaction.atomic
    def move_image(self, image, step):
        """Move the image ``step`` places (-1 up, +1 down); the images are renumbered 0, 1, 2..."""
        images = list(ProductImage.objects.select_for_update().filter(product_id=image.product_id))
        index = next(i for i, other in enumerate(images) if other.pk == image.pk)
        target = index + step
        if 0 <= target < len(images):
            images[index], images[target] = images[target], images[index]
        for sort_order, other in enumerate(images):
            if other.sort_order != sort_order:
                ProductImage.objects.filter(pk=other.pk).update(sort_order=sort_order)

    @staticmethod
    def delete_image(image):
        """Delete the image; products.signals removes the file after commit."""
        image.delete()
