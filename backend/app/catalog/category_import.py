import json
import posixpath
import re
import unicodedata
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from urllib.parse import urldefrag, urlsplit
from zipfile import ZipFile

import requests
from lxml import etree, html


SHEET_NS = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
OFFICE_REL_NS = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
XLSX_NS = {"s": SHEET_NS}
SECTION_HEADING = re.compile(
    r"^(?:технические\s+|основные\s+)?(?:характеристики|параметры)\b"
    r"|^(?:technical\s+|product\s+)?specifications?\b|^tech specs\b",
    re.IGNORECASE,
)
MARKERS = {
    "h1", "h2", "h3", "h4", "h5", "h6",
    "p", "strong", "b", "div", "span",
}
NON_TECHNICAL = {
    "артикул", "код товара", "sku", "цена", "наличие", "категория", "категории",
    "стоимость", "доставка", "параметр", "характеристика", "наименование", "значение",
    "название", "фото", "описание", "товар", "документация", "производитель",
    "model", "brand", "seller", "name", "price", "availability", "description",
    "mpn", "manufacturer", "category", "value", "parameter", "specification",
}
ALIASES = {
    "напряжение питания": (
        "рабочее напряжение питания", "питающее напряжение",
        "supply voltage", "operating voltage",
    ),
    "ток потребления": ("потребляемый ток", "current consumption", "supply current"),
    "габариты": ("размеры", "габаритные размеры", "dimensions"),
    "температурный диапазон": (
        "диапазон рабочих температур", "рабочая температура",
        "диапазон рабочей температуры", "operating temperature",
        "operating temperature range",
    ),
    "масса": ("вес", "weight", "mass"),
    "диаметр": ("diameter",),
    "высота": ("height",),
    "длина": ("length",),
    "ширина": ("width",),
}
PROPERTY_SEPARATOR = re.compile(r"\s*[:：]\s*|\s+[—–=]\s+")
NUMERIC_SEPARATOR = re.compile(
    r"\s+(?=(?:(?:от|до|более|менее|около|не менее|не более)\s+)?[+−-]?\d)",
    re.IGNORECASE,
)
SECTION_END = {
    "описание", "ресурсы", "комплектация", "подключение", "документация", "доставка",
    "отзывы", "description", "resources", "documentation", "reviews",
}


def clean(value):
    return " ".join(unicodedata.normalize("NFKC", value).split())


def name_key(value):
    return clean(value).strip(" .:;").casefold().replace("ё", "е")


SPEC_NAMES = {
    name_key(alias): canonical
    for canonical, aliases in ALIASES.items()
    for alias in (canonical, *aliases)
}


@dataclass(frozen=True)
class InventoryRow:
    sheet: str
    row: int
    category: str
    product: str
    url: str


def read_xml(archive, part):
    parser = etree.XMLParser(resolve_entities=False, no_network=True)
    return etree.fromstring(archive.read(part), parser)


def relationships(archive, part):
    folder, filename = posixpath.split(part)
    rel_path = posixpath.join(folder, "_rels", f"{filename}.rels")
    if rel_path not in archive.namelist():
        return {}
    return {element.get("Id"): element for element in read_xml(archive, rel_path)}


def shared_text(element):
    return "".join(element.xpath("./s:t/text() | ./s:r/s:t/text()", namespaces=XLSX_NS))


def read_cells(row, shared_strings):
    for cell in row.findall("s:c", XLSX_NS):
        column = cell.get("r", "").rstrip("0123456789")
        kind = cell.get("t")
        value = cell.findtext("s:v", "", XLSX_NS)
        if kind == "s":
            value = shared_strings[int(value)]
        elif kind == "inlineStr":
            value = shared_text(cell.find("s:is", XLSX_NS))
        yield column, value, cell.findtext("s:f", "", XLSX_NS)


def read_inventory(path):
    inventory = []
    sheet_counts = {}
    catalog_sheets = 0
    with ZipFile(path) as archive:
        workbook_part = "xl/workbook.xml"
        workbook = read_xml(archive, workbook_part)
        workbook_rels = relationships(archive, workbook_part)
        shared_strings = []
        if "xl/sharedStrings.xml" in archive.namelist():
            shared_strings = [
                shared_text(item) for item in read_xml(archive, "xl/sharedStrings.xml")
            ]
        for sheet in workbook.findall("s:sheets/s:sheet", XLSX_NS):
            name = sheet.get("name")
            sheet_counts[name] = None
            rel_id = sheet.get(f"{{{OFFICE_REL_NS}}}id")
            relationship = workbook_rels[rel_id]
            if not relationship.get("Type", "").endswith("/worksheet"):
                continue
            target = relationship.get("Target")
            part = target.lstrip("/") if target.startswith("/") else posixpath.normpath(
                posixpath.join("xl", target)
            )
            root = read_xml(archive, part)
            sheet_rels = relationships(archive, part)
            links = {
                link.get("ref"): sheet_rels[link.get(f"{{{OFFICE_REL_NS}}}id")].get("Target")
                for link in root.findall("s:hyperlinks/s:hyperlink", XLSX_NS)
                if link.get(f"{{{OFFICE_REL_NS}}}id") in sheet_rels
            }
            headers = {}
            for row in root.findall("s:sheetData/s:row", XLSX_NS):
                cells = {key: (value, formula) for key, value, formula in read_cells(row, shared_strings)}
                if not headers:
                    labels = {name_key(value): key for key, (value, _) in cells.items() if value}
                    if "категория" in labels and "название / модель" in labels:
                        headers = labels
                        sheet_counts[name] = 0
                        catalog_sheets += 1
                    continue
                category = clean(cells.get(headers["категория"], ("", ""))[0])
                if not category:
                    continue
                row_number = int(row.get("r"))
                product = clean(cells.get(headers["название / модель"], ("", ""))[0])
                info_column = headers.get("информация")
                value, formula = cells.get(info_column, ("", ""))
                formula_url = re.match(r'^\s*HYPERLINK\s*\(\s*"([^"]+)"', formula, re.I)
                url = links.get(f"{info_column}{row_number}") or (
                    formula_url.group(1) if formula_url else value.strip()
                )
                inventory.append(InventoryRow(name, row_number, category, product, url))
                sheet_counts[name] += 1
    if not catalog_sheets:
        raise ValueError('Не найдены столбцы «Категория» и «Название / Модель».')
    return inventory, sheet_counts


def spec_name(label, value):
    label = clean(label).strip("•*- .:;")
    value = clean(value)
    key = name_key(label)
    if (
        not 3 <= len(label) <= 200 or not value or len(value) > 400
        or key in NON_TECHNICAL or key.startswith(("http", "www."))
        or not any(character.isalpha() for character in label)
        or len(label.split()) > 12
    ):
        return None
    label = SPEC_NAMES.get(key, label)
    return label[0].upper() + label[1:]


def text_of(element):
    return clean(element.text_content())


def split_property(text):
    parts = PROPERTY_SEPARATOR.split(text, maxsplit=1)
    if len(parts) == 1:
        parts = NUMERIC_SEPARATOR.split(text, maxsplit=1)
    return spec_name(*parts) if len(parts) == 2 else None


def properties_in_block(element):
    tag = element.tag
    if tag == "tr":
        cells = element.xpath("./th | ./td")
        if len(cells) >= 2:
            return spec_name(text_of(cells[0]), text_of(cells[1]))
    if tag == "dt":
        sibling = element.getnext()
        if sibling is not None and sibling.tag == "dd":
            return spec_name(text_of(element), text_of(sibling))
    if tag in {"p", "li"} and not element.xpath(".//ul | .//ol | .//table"):
        return split_property(text_of(element))
    return None


def product_properties(data):
    pending = data if isinstance(data, list) else [data]
    for node in pending:
        if not isinstance(node, dict):
            continue
        kind = node.get("@type", [])
        if isinstance(kind, str):
            kind = [kind]
        if isinstance(kind, list) and any(
            item in {"Product", "IndividualProduct", "ProductModel"} for item in kind
            if isinstance(item, str)
        ):
            props = node.get("additionalProperty") or []
            if isinstance(props, dict):
                props = [props]
            if isinstance(props, list):
                for prop in props:
                    if not isinstance(prop, dict):
                        continue
                    name, value = prop.get("name"), prop.get("value")
                    if isinstance(name, str) and isinstance(value, (str, int, float)):
                        yield spec_name(name, str(value))
        graph = node.get("@graph")
        if isinstance(graph, list):
            yield from product_properties(graph)


def extract_specifications(raw_html, encoding=None):
    page = html.fromstring(raw_html, parser=html.HTMLParser(encoding=encoding))
    names = []
    for script in page.xpath("//script[@type='application/ld+json']"):
        try:
            names.extend(product_properties(json.loads(script.text or "")))
        except (ValueError, RecursionError):
            continue

    active_section = False
    table_rows = set(page.xpath(
        "//table[contains(concat(' ', normalize-space(@class), ' '), ' woocommerce-product-attributes ')]//tr"
    ))
    for element in page.xpath(
        "//*[not(ancestor-or-self::nav or ancestor-or-self::footer "
        "or ancestor-or-self::aside or ancestor-or-self::header)]"
    ):
        tag = element.tag
        if tag in {"h1", "h2", "h3", "h4", "h5", "h6"}:
            active_section = bool(SECTION_HEADING.search(text_of(element)))
            continue
        if tag in MARKERS and not len(element) and not element.xpath("ancestor::a"):
            label = text_of(element)
            if len(label) <= 100 and SECTION_HEADING.search(label):
                active_section = True
                continue
            if name_key(label) in SECTION_END:
                active_section = False
                continue
        if element in table_rows or (active_section and tag in {"p", "li", "tr", "dt"}):
            names.append(properties_in_block(element))
    return list({name_key(name): name for name in names if name}.values())


def web_url(url):
    try:
        parsed = urlsplit(url)
        if parsed.scheme in {"http", "https"} and parsed.hostname and not parsed.username:
            return urldefrag(url).url
    except ValueError:
        pass
    return ""


def fetch_specs(session, url, timeout):
    try:
        with session.get(url, timeout=(min(5, timeout), timeout), stream=True) as response:
            response.raise_for_status()
            content_type = response.headers.get("Content-Type", "").lower()
            if content_type and "html" not in content_type:
                return [], f"не HTML ({content_type.split(';')[0]})"
            body = bytearray()
            for chunk in response.iter_content(chunk_size=65536):
                body.extend(chunk)
                if len(body) > 4 * 1024 * 1024:
                    return [], "HTML превышает 4 МиБ"
            encoding = response.encoding if "charset=" in content_type else None
            try:
                names = extract_specifications(bytes(body), encoding)
            except LookupError:
                names = extract_specifications(bytes(body))
            return names, "ok" if names else "характеристики не распознаны"
    except requests.HTTPError as error:
        return [], f"HTTP {error.response.status_code}"
    except requests.RequestException as error:
        return [], type(error).__name__
    except (etree.LxmlError, ValueError):
        return [], "ошибка разбора HTML"


def fetch_domain(urls, timeout):
    results = {}
    with requests.Session() as session:
        session.headers.update({
            "User-Agent": "schema-catalog-inventory/1.0",
            "Accept": "text/html,application/xhtml+xml",
        })
        for url in urls:
            results[url] = fetch_specs(session, url, timeout)
            if results[url][1] == "HTTP 429":
                remaining = urls[len(results):]
                results.update(dict.fromkeys(remaining, ([], "домен ограничил запросы (HTTP 429)")))
                break
    return results


def build_report(rows, sheet_counts, workers, timeout, progress=None):
    domains = {}
    urls = dict.fromkeys(web_url(row.url) for row in rows)
    for url in filter(None, urls):
        host = urlsplit(url).hostname.removeprefix("www.")
        domains.setdefault(host, []).append(url)
    pages = {}
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = [pool.submit(fetch_domain, group, timeout) for group in domains.values()]
        for done, future in enumerate(as_completed(futures), start=1):
            pages.update(future.result())
            if progress and (done % 5 == 0 or done == len(futures)):
                progress(done, len(futures), len(pages))

    categories = {}
    sources = []
    statuses = Counter()
    for row in rows:
        specs = categories.setdefault(row.category, {})
        names, status = pages.get(
            web_url(row.url), ([], "некорректная ссылка" if row.url else "нет ссылки")
        )
        for name in names:
            specs.setdefault(name_key(name), name)
        statuses[status] += 1
        sources.append({**vars(row), "status": status, "specifications": names})
    return {
        "sheets": sheet_counts,
        "urls": len(pages),
        "statuses": dict(statuses),
        "categories": {
            category: sorted(specs.values(), key=name_key) for category, specs in categories.items()
        },
        "sources": sources,
    }
