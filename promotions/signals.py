from django.db import transaction
from django.db.models.signals import post_delete, post_save, pre_save
from django.dispatch import receiver

from promotions.models import Promotion


def _delete_after_commit(storage, name):
    transaction.on_commit(lambda: storage.delete(name))


@receiver(pre_save, sender=Promotion)
def remember_old_image(sender, instance, **kwargs):
    """Note the stored image name, so a replaced or removed image's file can be deleted after the save."""
    old = sender.objects.filter(pk=instance.pk).values_list("image", flat=True).first() if instance.pk else None
    instance._old_image_name = old or ""


@receiver(post_save, sender=Promotion)
def delete_replaced_image_file(sender, instance, **kwargs):
    old = getattr(instance, "_old_image_name", "")
    if old and old != instance.image.name:
        _delete_after_commit(instance.image.storage, old)


@receiver(post_delete, sender=Promotion)
def delete_image_file(sender, instance, **kwargs):
    """Remove the file once the delete is committed, so no files are orphaned."""
    if instance.image:
        _delete_after_commit(instance.image.storage, instance.image.name)
