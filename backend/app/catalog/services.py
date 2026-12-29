from app.catalog.models import Device, Category
from app.catalog.parser import DocumentParser
from app.catalog.filters import DeviceFilter
from django.shortcuts import get_object_or_404

class CatalogService:
    @staticmethod
    def get_all(filters: dict = None):
        qs = Device.objects.select_related("category").defer("embedding", "doc_text").order_by("pk")
        return DeviceFilter(qs, filters).apply() if filters else qs

    @staticmethod
    def get(pk: int) -> Device:
        return Device.objects.select_related("category").get(pk=pk)

    @staticmethod
    def get_categories():
        return Category.objects.prefetch_related("specifications").order_by("pk")

    @staticmethod
    def create(data: dict) -> Device:
        return Device.objects.create(**data)

    @staticmethod
    def update(pk: int, data: dict) -> Device:
        device = get_object_or_404(Device, pk=pk)
        for key, value in data.items():
            setattr(device, key, value)
        device.save()
        return Device.objects.select_related("category").get(pk=pk)

    @staticmethod
    def delete(pk: int) -> None:
        get_object_or_404(Device, pk=pk).delete()

    @staticmethod
    def rebuild_metadata(device: Device, *, using: str, clear_doc_text: bool = False) -> None:
        from app.catalog.embedding import EmbeddingService

        if device.documentation:
            device.doc_text = DocumentParser.parse(device.documentation.path)
        elif clear_doc_text:
            device.doc_text = ""

        device.embedding = EmbeddingService.create_for_device(device)
        Device.objects.using(using).filter(pk=device.pk).update(
            doc_text=device.doc_text,
            embedding=device.embedding,
        )
