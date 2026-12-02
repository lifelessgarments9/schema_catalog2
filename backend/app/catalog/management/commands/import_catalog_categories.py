import json
from pathlib import Path
from zipfile import BadZipFile

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from lxml import etree

from app.catalog.category_import import SPEC_NAMES, build_report, clean, name_key, read_inventory
from app.catalog.models import Category, Specification


def spec_key(name):
    key = name_key(name)
    return name_key(SPEC_NAMES.get(key, key))


def validate_categories(report):
    categories = report.get("categories") if isinstance(report, dict) else None
    if not isinstance(categories, dict) or not categories:
        raise ValueError("Отчёт не содержит категорий.")
    for category, names in categories.items():
        if not isinstance(category, str) or not 1 <= len(clean(category)) <= 100:
            raise ValueError(f"Недопустимое название категории: {category!r}")
        if not isinstance(names, list) or any(
            not isinstance(name, str) or not 1 <= len(clean(name)) <= 200 for name in names
        ):
            raise ValueError(f"Некорректный список характеристик категории {category!r}.")
    return categories


def apply_categories(categories):
    category_count = 0
    spec_count = 0
    with transaction.atomic():
        known_categories = {}
        for category in Category.objects.order_by("pk"):
            known_categories.setdefault(name_key(category.name), category)
        for source_name, names in categories.items():
            key = name_key(source_name)
            category = known_categories.get(key)
            if category is None:
                category, created = Category.objects.get_or_create(name=clean(source_name))
                known_categories[key] = category
                category_count += int(created)
            existing = {spec_key(name) for name in category.specifications.values_list("name", flat=True)}
            for name in names:
                key = spec_key(name)
                if key not in existing:
                    _, created = category.specifications.get_or_create(name=clean(name))
                    spec_count += int(created)
                    existing.add(key)
    return category_count, spec_count


class Command(BaseCommand):
    help = "Собирает категории Excel и названия характеристик по ссылкам из столбца «Информация»."

    def add_arguments(self, parser):
        source = parser.add_mutually_exclusive_group(required=True)
        source.add_argument("--xlsx", type=Path, help="Путь к исходной книге Excel.")
        source.add_argument("--from-report", type=Path, help="Прочитать готовый JSON без запросов к сайтам.")
        parser.add_argument("--report", type=Path, help="Сохранить отчёт о категориях и источниках в JSON.")
        parser.add_argument("--apply", action="store_true", help="Записать новые категории и характеристики в БД.")
        parser.add_argument("--workers", type=int, default=6, help="Число параллельно опрашиваемых доменов.")
        parser.add_argument("--timeout", type=int, default=10, help="Тайм-аут чтения ответа в секундах.")

    def handle(self, *args, **options):
        source = options["xlsx"]
        report_path = options["report"]
        workers, timeout = options["workers"], options["timeout"]
        if not 1 <= workers <= 16 or timeout < 1:
            raise CommandError("Укажи --workers от 1 до 16 и --timeout больше нуля.")
        if report_path and report_path.resolve() == (source or options["from_report"]).resolve():
            raise CommandError("Путь к отчёту должен отличаться от пути к исходному файлу.")
        try:
            if source:
                rows, sheets = read_inventory(source)
                self.stdout.write(f"Строк в листах с категориями: {len(rows)}. Проверяю ссылки…")
                self.stdout.flush()
                report = build_report(rows, sheets, workers, timeout, progress=self.show_progress)
            else:
                report = json.loads(options["from_report"].read_text(encoding="utf-8-sig"))
            categories = validate_categories(report)
            if report_path:
                report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        except (OSError, ValueError, KeyError, BadZipFile, etree.XMLSyntaxError) as error:
            raise CommandError(str(error)) from error

        for category, names in categories.items():
            self.stdout.write(f"{category} — характеристик: {len(names)}")
        self.stdout.write(f"Категорий: {len(categories)}")
        for status, count in report.get("statuses", {}).items():
            self.stdout.write(f"Строк ({status}): {count}")
        if not options["apply"]:
            self.stdout.write("Предпросмотр. Для записи в БД добавь --apply.")
            return
        category_count, spec_count = apply_categories(categories)
        self.stdout.write(self.style.SUCCESS(
            f"Создано категорий: {category_count}. Создано характеристик: {spec_count}."
        ))

    def show_progress(self, done, total, urls):
        self.stdout.write(f"Обработано доменов: {done}/{total}. Ссылок: {urls}.")
        self.stdout.flush()
