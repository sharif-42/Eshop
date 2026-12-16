from django.core.cache import cache
from django.db import transaction
from django.db.models.signals import post_delete, post_save
from django.dispatch import receiver

from products.models import Product, ProductImage
from products.services.product_service import product_cache_key


@receiver(post_save, sender=Product)
@receiver(post_delete, sender=Product)
def forget_cached_product(sender, instance, **kwargs):
    """Product detail caches the instance by code; drop it so edits (and a reused code) show at once."""
    cache.delete(product_cache_key(instance.code))


@receiver(post_delete, sender=ProductImage)
def delete_image_file(sender, instance, **kwargs):
    """Remove the file once the delete is committed (also when the product is deleted), so no files are orphaned."""
    if instance.image:
        storage, name = instance.image.storage, instance.image.name
        transaction.on_commit(lambda: storage.delete(name))
