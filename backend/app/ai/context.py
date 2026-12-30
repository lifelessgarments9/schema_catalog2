from app.catalog.embedding import EmbeddingService


class ContextBuilder:
    def build(self, scored_devices: list, *, compact=False) -> str:
        if not scored_devices:
            return "Подходящие устройства не найдены."

        parts = []
        for i, (device, _score) in enumerate(scored_devices, 1):
            if compact:
                text = f"Название: {device.name}\nХарактеристики: {device.specifications}\n{device.description}"
            else:
                text = EmbeddingService.build_device_text(device, doc_limit=5000)
            limit = min(800, 5000 // len(scored_devices)) if compact else 12000 // len(scored_devices)
            parts.append(f"Устройство {i}\n{text[:limit]}")

        return "\n\n".join(parts)
