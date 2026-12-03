import json
import unicodedata
from pathlib import Path

from django.core.checks import Tags
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from app.catalog.models import Category, Specification


def clean_name(value):
    return " ".join(unicodedata.normalize("NFKC", value).split())


def name_key(value):
    return clean_name(value).strip(" .:;").casefold().replace("ё", "е")


def validate_name(value, max_length, context):
    name = clean_name(value) if isinstance(value, str) else ""
    if not name_key(name) or len(name) > max_length:
        raise CommandError(f"{context}. Ожидается название длиной до {max_length} символов.")
    return name


def read_categories(path):
    try:
        with path.open(encoding="utf-8-sig") as file:
            report = json.load(file)
    except (OSError, ValueError) as error:
        raise CommandError(f"Ошибка чтения JSON {path}: {error}") from error

    categories = report.get("categories") if isinstance(report, dict) else None
    if not isinstance(categories, dict) or not categories:
        raise CommandError('В JSON требуется непустой объект "categories".')

    validated = {}
    seen_categories = set()
    category_max_length = Category._meta.get_field("name").max_length
    specification_max_length = Specification._meta.get_field("name").max_length
    for raw_category, raw_specifications in categories.items():
        name = validate_name(raw_category, category_max_length, f"Название категории {raw_category!r}")
        key = name_key(name)
        if key in seen_categories:
            raise CommandError(f"Категория {name!r} встречается в JSON несколько раз.")
        if not isinstance(raw_specifications, list):
            raise CommandError(f"Для категории {name!r} требуется массив названий характеристик.")

        seen_categories.add(key)
        specifications = {}
        for index, value in enumerate(raw_specifications, start=1):
            specification = validate_name(
                value, specification_max_length, f"Категория {name!r}, характеристика №{index}"
            )
            specifications.setdefault(name_key(specification), specification)
        validated[name] = specifications
    return validated


def find_changes(categories):
    existing_categories = {}
    for category in Category.objects.order_by("pk"):
        existing_categories.setdefault(name_key(category.name), category)

    for name, specifications in categories.items():
        category = existing_categories.get(name_key(name))
        existing_specifications = set()
        if category is not None:
            existing_specifications = {
                name_key(value) for value in category.specifications.values_list("name", flat=True)
            }
        missing = [value for key, value in specifications.items() if key not in existing_specifications]
        if category is None or missing:
            yield category, name, missing


def apply_categories(categories):
    category_count = 0
    specification_count = 0
    with transaction.atomic():
        for category, name, specifications in find_changes(categories):
            if category is None:
                category, created = Category.objects.get_or_create(name=name)
                category_count += int(created)
            for specification in specifications:
                _, created = category.specifications.get_or_create(name=specification)
                specification_count += int(created)
    return category_count, specification_count


class Command(BaseCommand):
    help = 'Добавляет категории и характеристики из объекта "categories" в JSON.'
    requires_system_checks = [Tags.models]
    requires_migrations_checks = True

    def add_arguments(self, parser):
        parser.add_argument("--from-report", required=True, type=Path, help="Путь к JSON-файлу.")
        parser.add_argument("--apply", action="store_true", help="Записать изменения в базу данных.")

    def handle(self, *args, **options):
        categories = read_categories(options["from_report"])
        if options["apply"]:
            category_count, specification_count = apply_categories(categories)
            self.stdout.write(self.style.SUCCESS(
                f"Создано категорий: {category_count}. Создано характеристик: {specification_count}."
            ))
            return

        category_count = 0
        specification_count = 0
        for category, name, specifications in find_changes(categories):
            category_count += int(category is None)
            specification_count += len(specifications)
            status = "новая категория" if category is None else "существующая категория"
            self.stdout.write(f"{name} ({status}) — новых характеристик: {len(specifications)}")
        self.stdout.write(
            f"К добавлению категорий: {category_count}. Характеристик: {specification_count}."
        )
        self.stdout.write("Предпросмотр. Для записи в базу добавьте --apply.")
