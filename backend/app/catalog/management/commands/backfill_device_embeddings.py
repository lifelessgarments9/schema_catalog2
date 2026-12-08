from concurrent.futures import ThreadPoolExecutor, as_completed
from contextlib import closing
from itertools import batched

from django.conf import settings
from django.core.cache import cache
from django.core.checks import Tags
from django.core.management.base import BaseCommand, CommandError
from django.db.models import Q, TextField
from django.db.models.functions import Cast

from app.catalog.models import Device
from app.catalog.services import CACHE_KEY


class Command(BaseCommand):
    help = "Заполняет отсутствующие эмбеддинги устройств через Ollama."
    requires_system_checks = [Tags.models]
    requires_migrations_checks = True

    def add_arguments(self, parser):
        parser.add_argument(
            "--workers", type=int, default=2, help="Число параллельных запросов к Ollama (по умолчанию 2)."
        )
        parser.add_argument("--limit", type=int, help="Максимальное число устройств за запуск.")

    def handle(self, *args, **options):
        workers = options["workers"]
        limit = options["limit"]
        if workers < 1:
            raise CommandError("--workers должен быть больше нуля.")
        if limit is not None and limit < 1:
            raise CommandError("--limit должен быть больше нуля.")

        missing = Device.objects.filter(Q(embedding=[]) | Q(embedding=None) | Q(embedding__isnull=True))
        ids = list(missing.order_by("pk").values_list("pk", flat=True)[:limit])
        total = len(ids)
        if not total:
            self.stdout.write("Устройств без эмбеддинга нет.")
            return

        from ollama import Client

        from app.catalog.embedding import EmbeddingService

        self.stdout.write(f"К обработке: {total}. Параллельных запросов к Ollama: {min(workers, total)}.")
        saved = skipped = failed = 0
        processed = 0
        # Compare specifications in their stored form, including older JSON formatting.
        candidates = missing.annotate(specifications_text=Cast("specifications", TextField()))

        with closing(Client(host=settings.OLLAMA_BASE_URL, timeout=120.0)) as client:
            with ThreadPoolExecutor(max_workers=workers) as executor:
                for batch in batched(ids, workers):
                    # Keep ORM calls in the main thread and finish reads before writing to SQLite.
                    devices = candidates.filter(pk__in=batch).only("name", "description", "specifications", "doc_text")
                    pending = {
                        executor.submit(EmbeddingService.create_for_device, device, ollama_client=client): device
                        for device in list(devices)
                    }
                    missing_from_batch = len(batch) - len(pending)
                    skipped += missing_from_batch
                    processed += missing_from_batch
                    for future in as_completed(pending):
                        device = pending[future]
                        processed += 1
                        label = f"[{processed}/{total}] #{device.pk} {device.name}"
                        try:
                            embedding = future.result()
                            if not embedding:
                                raise ValueError("Ollama вернула пустой вектор.")
                        except Exception as error:
                            failed += 1
                            self.stderr.write(f"{label} — ошибка {type(error).__name__}: {error}")
                            continue

                        updated = candidates.filter(
                            pk=device.pk,
                            name=device.name,
                            description=device.description,
                            specifications_text=device.specifications_text,
                            doc_text=device.doc_text,
                        ).update(embedding=embedding)
                        if updated:
                            saved += 1
                            cache.delete(CACHE_KEY)
                            self.stdout.write(f"{label} — сохранено.")
                        else:
                            skipped += 1
                            self.stdout.write(f"{label} — запись изменилась во время обработки или была удалена.")

        self.stdout.write(f"Сохранено: {saved}. Пропущено: {skipped}. Ошибок: {failed}.")
        if failed:
            raise CommandError("Часть эмбеддингов не создана. Повторный запуск обработает оставшиеся записи.")
