import json
import logging
from pathlib import Path, PurePosixPath
from uuid import uuid4
from zipfile import BadZipFile, ZipFile

from django.core.cache import cache
from django.core.checks import Tags
from django.core.files.base import ContentFile
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from PIL import Image

from app.catalog.management.commands.import_catalog_categories import name_key, validate_name
from app.catalog.models import Category, Device, DeviceImportRecord, Specification
from app.catalog.parser import DocumentParser
from app.catalog.services import CACHE_KEY

logger = logging.getLogger(__name__)


def text_value(value, label, max_length=None):
    if not isinstance(value, str) or (max_length is not None and len(value) > max_length):
        raise CommandError(f"Недопустимое текстовое поле {label}.")
    return value


def archive_member(archive, value, directory, label):
    if value is None or value == "":
        return None
    if not isinstance(value, str):
        raise CommandError(f"{label}: ожидается путь к файлу внутри ZIP.")
    path = PurePosixPath(value)
    if (
        "\\" in value
        or ":" in value
        or path.is_absolute()
        or ".." in path.parts
        or len(path.parts) < 2
        or path.parts[0] != directory
        or path.as_posix() != value
    ):
        raise CommandError(f"{label}: недопустимый путь {value!r}.")
    try:
        member = archive.getinfo(value)
    except KeyError as error:
        raise CommandError(f"{label}: файл {value!r} отсутствует в ZIP.") from error
    if member.is_dir() or not member.file_size:
        raise CommandError(f"{label}: файл {value!r} пуст или является папкой.")
    return member


def read_package(archive):
    if len(set(archive.namelist())) != len(archive.namelist()):
        raise CommandError("В ZIP есть повторяющиеся пути.")
    try:
        index = json.loads(archive.read("devices.json").decode("utf-8-sig"))
    except KeyError as error:
        raise CommandError("В корне ZIP должен находиться devices.json.") from error
    if not isinstance(index, dict) or index.get("format_version") != 1:
        raise CommandError("Ожидается devices.json с format_version = 1.")

    source = {
        key: validate_name(index.get(key), 255, key)
        for key in ("source_workbook", "source_sheet")
    }
    devices = index.get("devices")
    if not isinstance(devices, list) or not devices:
        raise CommandError("В devices.json требуется непустой массив devices.")

    seen = set()
    rows = []
    for position, row in enumerate(devices, start=1):
        if not isinstance(row, dict):
            raise CommandError(f"Позиция {position}: ожидается объект устройства.")
        source_id = validate_name(row.get("id"), 100, f"ID позиции {position}")
        if source_id in seen:
            raise CommandError(f"ID {source_id!r} повторяется в архиве.")
        if row.get("sheet", source["source_sheet"]) != source["source_sheet"]:
            raise CommandError(f"{source_id}: лист отличается от source_sheet.")
        seen.add(source_id)

        quantity = row.get("quantity")
        if quantity is not None and (type(quantity) is not int or not 0 <= quantity <= 2147483647):
            raise CommandError(f"{source_id}: количество должно быть целым неотрицательным числом.")
        raw_specifications = row.get("specifications", {})
        if not isinstance(raw_specifications, dict):
            raise CommandError(f"{source_id}: specifications должен быть объектом.")
        specifications = {}
        for field, value in raw_specifications.items():
            field = validate_name(field, 200, f"{source_id}: название характеристики")
            specifications.setdefault(name_key(field), (field, text_value(value, f"{source_id}, {field}")))

        rows.append({
            "id": source_id,
            "name": validate_name(row.get("name"), 255, f"{source_id}: название устройства"),
            "category": validate_name(row.get("category"), 100, f"{source_id}: категория"),
            "description": text_value(row.get("description", ""), f"{source_id}: описание"),
            "manufacturer": text_value(
                row.get("storage_location", ""), f"{source_id}: место хранения", max_length=255
            ),
            "quantity": quantity,
            "specifications": specifications,
            "image": archive_member(archive, row.get("image"), "images", f"{source_id}: фото"),
            "documentation": archive_member(archive, row.get("documentation"), "pdf", f"{source_id}: PDF"),
        })
    return source, rows


def validate_assets(archive, rows):
    checked = set()
    for row in rows:
        for field in ("image", "documentation"):
            member = row[field]
            if member is None or member.filename in checked:
                continue
            try:
                with ContentFile(archive.read(member)) as file:
                    if field == "image":
                        with Image.open(file) as image:
                            image.verify()
                    elif PurePosixPath(member.filename).suffix.lower() != ".pdf" or file.read(5) != b"%PDF-":
                        raise ValueError("ожидается PDF")
            except (OSError, ValueError, BadZipFile, SyntaxError) as error:
                raise CommandError(f"Повреждён или имеет неверный формат файл {member.filename!r}: {error}") from error
            checked.add(member.filename)


def pending_rows(source, rows):
    imported = set(DeviceImportRecord.objects.filter(**source).values_list("source_id", flat=True))
    return [row for row in rows if row["id"] not in imported]


def prepare_categories(rows):
    categories = {}
    for category in Category.objects.order_by("pk"):
        categories.setdefault(name_key(category.name), category)

    templates = {}
    for row in rows:
        key = name_key(row["category"])
        if key not in categories:
            categories[key], _ = Category.objects.get_or_create(name=row["category"])
        category = categories[key]
        if key not in templates:
            templates[key] = {}
            for name in category.specifications.values_list("name", flat=True):
                templates[key].setdefault(name_key(name), name)
        for field, (name, _) in row["specifications"].items():
            if field not in templates[key]:
                specification, _ = Specification.objects.get_or_create(category=category, name=name)
                templates[key][field] = specification.name
    return categories, templates


def save_asset(archive, member, field, saved_files):
    if member is None:
        return
    suffix = PurePosixPath(member.filename).suffix.lower()
    field.save(f"import-{uuid4().hex}{suffix}", ContentFile(archive.read(member)), save=False)
    saved_files.append((field.storage, field.name))


def import_devices(archive, source, rows, with_embeddings):
    # File storage is not part of the database transaction.
    saved_files = []
    try:
        with transaction.atomic(durable=True):
            rows = pending_rows(source, rows)
            if not rows:
                return 0
            categories, templates = prepare_categories(rows)
            devices = []
            if with_embeddings:
                from app.catalog.embedding import EmbeddingService

            for row in rows:
                key = name_key(row["category"])
                stock = row["quantity"] or 0
                device = Device(
                    name=row["name"],
                    category=categories[key],
                    description=row["description"],
                    manufacturer=row["manufacturer"],
                    quantity=stock,
                    quantity_storage=stock,
                    quantity_rented=0,
                    is_available=stock > 0,
                    specifications={
                        name: row["specifications"].get(field, ("", ""))[1]
                        for field, name in templates[key].items()
                    },
                )
                save_asset(archive, row["image"], device.image, saved_files)
                save_asset(archive, row["documentation"], device.documentation, saved_files)
                if device.documentation:
                    device.doc_text = DocumentParser.parse(device.documentation.path)
                if with_embeddings:
                    device.embedding = EmbeddingService.create_for_device(device)
                devices.append(device)

            Device.objects.bulk_create(devices)
            DeviceImportRecord.objects.bulk_create([
                DeviceImportRecord(**source, source_id=row["id"], device=device)
                for row, device in zip(rows, devices, strict=True)
            ])
    except BaseException:
        for storage, name in reversed(saved_files):
            try:
                storage.delete(name)
            except OSError:
                logger.exception("Не удалось убрать файл отменённого импорта %s", name)
        raise

    cache.delete(CACHE_KEY)
    return len(devices)


class Command(BaseCommand):
    help = "Добавляет устройства из ZIP с devices.json, папками images и pdf."
    requires_system_checks = [Tags.models]
    requires_migrations_checks = True

    def add_arguments(self, parser):
        parser.add_argument("--from-zip", required=True, type=Path, help="Путь к архиву устройств.")
        parser.add_argument("--apply", action="store_true", help="Записать устройства и файлы.")
        parser.add_argument("--with-embeddings", action="store_true", help="Рассчитать эмбеддинги через Ollama.")

    def handle(self, *args, **options):
        try:
            with ZipFile(options["from_zip"]) as archive:
                source, rows = read_package(archive)
                pending = pending_rows(source, rows)
                validate_assets(archive, pending)
                self.stdout.write(
                    f"В архиве: {len(rows)}. К добавлению: {len(pending)}. "
                    f"Уже импортировано: {len(rows) - len(pending)}."
                )
                if pending:
                    self.stdout.write(
                        f"Фото: {sum(row['image'] is not None for row in pending)}. "
                        f"PDF: {sum(row['documentation'] is not None for row in pending)}. "
                        f"Пустое количество (будет 0): {sum(row['quantity'] is None for row in pending)}."
                    )
                if not options["apply"]:
                    self.stdout.write("Предпросмотр. Для записи в базу добавьте --apply.")
                    return

                created = import_devices(archive, source, pending, options["with_embeddings"])
        except (OSError, ValueError, BadZipFile) as error:
            raise CommandError(f"Ошибка импорта ZIP: {error}") from error

        self.stdout.write(self.style.SUCCESS(f"Добавлено устройств: {created}."))
