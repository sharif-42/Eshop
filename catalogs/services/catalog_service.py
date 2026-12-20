from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Max

from catalogs.models import Catalog, CatalogImage, CatalogProduct


class CatalogService:
    model = Catalog

    def get_active_catalog_list(self, with_images=False):
        """Active catalogs, ordered by sort_order then name; ``with_images`` prefetches their images (in order)."""
        catalogs = self.model.objects.filter(is_active=True).order_by("sort_order", "name")
        return catalogs.prefetch_related("images") if with_images else catalogs

    def get_product_catalogs(self, product):
        """Active catalogs the product is linked to, in the same order as the catalog list."""
        return self.get_active_catalog_list().filter(catalog_products__product=product)

    @staticmethod
    def set_product_catalogs(product, catalogs):
        """Put the product in exactly these catalogs (links to other catalogs are removed)."""
        CatalogProduct.objects.filter(product=product).exclude(catalog__in=catalogs).delete()
        linked = set(CatalogProduct.objects.filter(product=product).values_list("catalog_id", flat=True))
        CatalogProduct.objects.bulk_create(
            [CatalogProduct(catalog=catalog, product=product) for catalog in catalogs if catalog.pk not in linked])

    # --- staff edits (dashboard) ---------------------------------------------------------------

    def create_catalog(self, data, user) -> Catalog:
        """Create a catalog from form ``data`` (model fields)."""
        catalog = self.model(**data, created_by=user, updated_by=user)
        catalog.save()
        return catalog

    @staticmethod
    def update_catalog(catalog, data, user) -> Catalog:
        """Change the fields in ``data``; the code is kept, since shop filter links use it."""
        data.pop("code", None)
        for field, value in data.items():
            setattr(catalog, field, value)
        catalog.updated_by = user
        catalog.save()
        return catalog

    @staticmethod
    def add_product(catalog, product) -> bool:
        """Link ``product`` to ``catalog``; False when it was already there."""
        _, created = CatalogProduct.objects.get_or_create(catalog=catalog, product=product)
        return created

    @staticmethod
    def remove_product(catalog, product) -> bool:
        """Unlink ``product`` from ``catalog``; False when it wasn't there."""
        deleted, _ = CatalogProduct.objects.filter(catalog=catalog, product=product).delete()
        return bool(deleted)

    # --- images (dashboard) ----------------------------------------------------------------------

    @transaction.atomic
    def add_images(self, catalog, files) -> list:
        """
        Add uploaded ``files`` after the existing images, in the order given. Each is validated
        (type, size); a ValidationError names the file and nothing is saved.
        """
        last = CatalogImage.objects.filter(catalog=catalog).aggregate(last=Max("sort_order"))["last"]
        sort_order = 0 if last is None else last + 1
        images = []
        for upload in files:
            image = CatalogImage(catalog=catalog, image=upload, sort_order=sort_order)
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
    def update_image(image, alt_text):
        """Set the image's alt text."""
        image.alt_text = alt_text
        image.full_clean()
        image.save()
        return image

    @transaction.atomic
    def move_image(self, image, step):
        """Move the image ``step`` places (-1 up, +1 down); the images are renumbered 0, 1, 2..."""
        images = list(CatalogImage.objects.select_for_update().filter(catalog_id=image.catalog_id))
        index = next(i for i, other in enumerate(images) if other.pk == image.pk)
        target = index + step
        if 0 <= target < len(images):
            images[index], images[target] = images[target], images[index]
        for sort_order, other in enumerate(images):
            if other.sort_order != sort_order:
                CatalogImage.objects.filter(pk=other.pk).update(sort_order=sort_order)

    @staticmethod
    def delete_image(image):
        """Delete the image; catalogs.signals removes the file after commit."""
        image.delete()
