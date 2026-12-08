import json
from pathlib import Path

from django.core.cache import cache
from django.core.checks import Tags
from django.core.management.base import BaseCommand, CommandError

from app.catalog.models import Device
from app.catalog.services import CACHE_KEY


class Command(BaseCommand):
    help = "Заполняет пустые описания устройств из JSON по точному названию."
    requires_system_checks = [Tags.models]

    def add_arguments(self, parser):
        parser.add_argument("--from-json", type=Path, required=True, help="Путь к JSON с описаниями.")
        parser.add_argument("--apply", action="store_true", help="Записать изменения. По умолчанию только проверка.")

    def handle(self, *args, **options):
        path = options["from_json"]
        try:
            rows = json.loads(path.read_text(encoding="utf-8-sig"))
        except (OSError, ValueError) as error:
            raise CommandError(f"Не удалось прочитать {path}: {error}") from error
        if not isinstance(rows, list):
            raise CommandError("Ожидается JSON-массив объектов с полями name и description.")

        descriptions = {}
        for index, row in enumerate(rows, start=1):
            if not isinstance(row, dict):
                raise CommandError(f"Запись {index} должна быть объектом.")
            name, description = row.get("name"), row.get("description")
            if not isinstance(name, str) or not name.strip():
                raise CommandError(f"В записи {index} отсутствует название.")
            if not isinstance(description, str) or not description.strip():
                raise CommandError(f"В записи {index} отсутствует описание.")
            description = description.strip()
            if descriptions.setdefault(name, description) != description:
                raise CommandError(f"Для {name!r} указаны разные описания.")

        apply = options["apply"]
        updated = eligible = populated = 0
        for name, description in descriptions.items():
            matches = list(Device.objects.filter(name=name).values_list("pk", "description"))
            if not matches:
                self.stderr.write(f"Устройство не найдено: {name}")
            for pk, current_description in matches:
                if current_description and current_description.strip():
                    populated += 1
                    continue
                eligible += 1
                if apply:
                    updated += Device.objects.filter(
                        pk=pk, name=name, description=current_description,
                    ).update(description=description)

        if updated:
            cache.delete(CACHE_KEY)

        self.stdout.write(
            f"Названий в файле: {len(descriptions)}. "
            f"Устройств с пустым описанием: {eligible}. Уже с описанием: {populated}."
        )
        if apply:
            self.stdout.write(f"Обновлено: {updated}. Изменились во время обработки: {eligible - updated}.")
        else:
            self.stdout.write("Проверка завершена. Для записи добавьте --apply.")
