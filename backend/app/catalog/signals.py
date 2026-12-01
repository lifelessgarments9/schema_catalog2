from functools import partial

from django.db import transaction
from django.db.models.signals import post_save, post_delete
from django.dispatch import receiver

from .models import Device, Specification


def _delete_unreferenced_device_file(storage, field_name, name, using):
    if Device.objects.using(using).filter(**{field_name: name}).exists():
        return
    storage.delete(name)


@receiver(post_save, sender=Device)
def on_device_save(sender, instance, created, **kwargs):
    if getattr(instance, '_updating_meta', False):
        return

    from .services import CatalogService

    instance._updating_meta = True
    try:

        updated_fields = kwargs.get('update_fields')
        if updated_fields and not {'documentation', 'doc_text', 'name', 'description', 'specifications'}.intersection(
                updated_fields):
            return

        has_changes = False

        if instance.documentation and not instance.doc_text:
            CatalogService.store_doc_text(instance)
            has_changes = True

        if created or has_changes or not instance.embedding:
            CatalogService.store_embedding(instance)

    finally:
        instance._updating_meta = False


@receiver(post_delete, sender=Device)
def delete_device_files(sender, instance, **kwargs):
    using = kwargs.get("using")
    for field_name in ("image", "documentation"):
        field_file = getattr(instance, field_name)
        if not field_file:
            continue

        transaction.on_commit(
            partial(
                _delete_unreferenced_device_file,
                field_file.storage,
                field_name,
                field_file.name,
                using,
            ),
            using=using,
        )


@receiver(post_save, sender=Specification)
def add_specification_to_devices(sender, instance, created, **kwargs):
    if not created:
        return

    devices = Device.objects.filter(category=instance.category)

    for device in devices:
        specifications = device.specifications or {}

        if instance.name not in specifications:
            specifications[instance.name] = ""

            Device.objects.filter(pk=device.pk).update(
                specifications=specifications
            )

@receiver(post_delete, sender=Specification)
def remove_specification_from_devices(sender, instance, **kwargs):
    devices = Device.objects.filter(category=instance.category)

    for device in devices:
        specifications = device.specifications or {}

        if instance.name in specifications:
            specifications.pop(instance.name)

            Device.objects.filter(pk=device.pk).update(
                specifications=specifications
            )