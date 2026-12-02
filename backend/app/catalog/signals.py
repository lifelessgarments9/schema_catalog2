from functools import partial

from django.core.cache import cache
from django.db import transaction
from django.db.models.signals import pre_save, post_save, post_delete
from django.dispatch import receiver

from .models import Device, Specification


def _delete_unreferenced_device_file(storage, field_name, name, using):
    if Device.objects.using(using).filter(**{field_name: name}).exists():
        return
    storage.delete(name)


@receiver(post_save, sender=Device)
@receiver(post_delete, sender=Device)
def invalidate_device_list_cache(sender, using, **kwargs):
    from .services import CACHE_KEY

    transaction.on_commit(partial(cache.delete, CACHE_KEY), using=using)


@receiver(pre_save, sender=Device)
def detect_device_changes(sender, instance, using, update_fields, raw, **kwargs):
    instance._rebuild_metadata = False
    instance._clear_document_text = False
    if raw or instance.pk is None:
        return

    fields = [
        field.attname
        for field in sender._meta.concrete_fields
        if not field.primary_key
        and field.name not in {"image", "embedding"}
        and (update_fields is None or field.name in update_fields or field.attname in update_fields)
    ]
    if not fields:
        return

    previous = sender.objects.using(using).filter(pk=instance.pk).values(*fields).first()
    if previous is None:
        return

    documentation_changed = False
    if "documentation" in previous:
        documentation = instance.documentation
        documentation_changed = (
            str(documentation) != (previous.pop("documentation") or "")
            or bool(documentation and not documentation._committed)
        )
        instance._clear_document_text = documentation_changed and not documentation

    instance._rebuild_metadata = documentation_changed or any(
        getattr(instance, field) != value for field, value in previous.items()
    )


@receiver(post_save, sender=Device)
def on_device_save(sender, instance, created, using, update_fields, raw, **kwargs):
    if raw or not (created or instance._rebuild_metadata):
        return

    from .services import CatalogService

    # A partial save can leave unrelated in-memory changes that must not enter the embedding.
    device = instance if update_fields is None else sender.objects.using(using).get(pk=instance.pk)
    CatalogService.rebuild_metadata(device, using=using, clear_doc_text=instance._clear_document_text)
    instance.doc_text = device.doc_text
    instance.embedding = device.embedding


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
