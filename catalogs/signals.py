from django.db import transaction
from django.db.models.signals import post_delete
from django.dispatch import receiver

from catalogs.models import CatalogImage


@receiver(post_delete, sender=CatalogImage)
def delete_image_file(sender, instance, **kwargs):
    """Remove the file once the delete is committed (also when the catalog is deleted), so no files are orphaned."""
    if instance.image:
        storage, name = instance.image.storage, instance.image.name
        transaction.on_commit(lambda: storage.delete(name))
