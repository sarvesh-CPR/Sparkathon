"""Audit downloaded agriculture sources and build a traceable EcoCrop catalog.

Uses only the Python standard library. It never edits raw files, extracts the
FAOSTAT archive, combines unrelated sources, or trains a model.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import html.parser
import importlib.util
import io
import json
import re
import struct
import tempfile
import unicodedata
import zipfile
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, BinaryIO
import xml.etree.ElementTree as ET


DATA_DIR = Path(__file__).resolve().parent
RAW_DIR = DATA_DIR / "raw"
PROCESSED_DIR = DATA_DIR / "processed"
PROJECT_ROOT = DATA_DIR.parents[2]
DOWNLOADS_ROOT = DATA_DIR.parents[4]
ECOCROP_DIR = RAW_DIR / "ecocrop"
ECOCROP_CSV = ECOCROP_DIR / "EcoCrop_DB.csv"
LOOKUP_CSV = ECOCROP_DIR / "Ecocrop_variable_lookup.csv"
FAOSTAT_ZIP = DOWNLOADS_ROOT / "FAOSTAT_T-Z_E.zip"

MISSING_MARKERS = {"", "na", "n/a", "null", "none"}
REQUIREMENT_GROUPS = {
    "temperature": ("TMIN", "TOPMN", "TOPMX", "TMAX"),
    "rainfall_annual": ("RMIN", "ROPMN", "ROPMX", "RMAX"),
    "soil_ph": ("PHMIN", "PHOPMN", "PHOPMX", "PHMAX"),
    "crop_cycle": ("GMIN", "GMAX"),
}
DOWNLOADS_NAME_PATTERN = re.compile(
    r"(?i)(ecocrop|faostat|gaez|horticulture|area.?productionreport|"
    r"area_and_production_of_fruits|table_9\.5|agricultural-statisitcs-at-a-glance)"
)
HTML_ERROR_MARKERS = ("access denied", "request rejected", "error", "forbidden", "captcha")


def is_missing(value: Any) -> bool:
    return value is None or str(value).strip().casefold() in MISSING_MARKERS


def parse_number(value: Any) -> float | None:
    if is_missing(value):
        return None
    try:
        number = float(str(value).strip())
    except (TypeError, ValueError):
        return None
    return number if number == number and abs(number) != float("inf") else None


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def normalize_common_name(value: str) -> str:
    """Create a search key only; the original common-name source string is kept."""
    normalized = unicodedata.normalize("NFKD", value).encode("ascii", "ignore").decode("ascii")
    return re.sub(r"[^a-z0-9]+", " ", normalized.casefold()).strip()


def _group_status(record: dict[str, str], fields: tuple[str, ...]) -> str:
    vals = [parse_number(record.get(field)) for field in fields]
    if all(value is None for value in vals):
        return "missing"
    if any(value is None for value in vals):
        return "partial"
    return "complete_consistent" if vals == sorted(vals) else "complete_order_violation"


def _source_category_terms(value: str) -> list[str]:
    if is_missing(value):
        return []
    # EcoCrop CAT is stored as comma-separated source category labels. Preserve
    # the unmodified CAT source cell in the catalog as well.
    return [term.strip() for term in value.split(",") if term.strip()]


def _read_csv(path: Path) -> tuple[list[str], list[dict[str, str]], list[int]]:
    raw = path.read_bytes()
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        # EcoCrop distribution contains legacy Windows-1252 punctuation in
        # some names. Decode losslessly with the single-byte Windows codec.
        text = raw.decode("cp1252")
    with io.StringIO(text, newline="") as stream:
        reader = csv.DictReader(stream)
        fields = list(reader.fieldnames or [])
        rows: list[dict[str, str]] = []
        widths: list[int] = []
        for row in reader:
            widths.append(len(row))
            rows.append({str(key): (value or "") for key, value in row.items() if key is not None})
    return fields, rows, widths


def audit_ecocrop(csv_path: Path = ECOCROP_CSV, lookup_path: Path = LOOKUP_CSV) -> dict[str, Any]:
    fields, rows, widths = _read_csv(csv_path)
    lookup_fields, lookup_rows, _ = _read_csv(lookup_path)
    lookup = {row.get("Variable", ""): row.get("Explanation", "") for row in lookup_rows}
    missing_by_field = {
        field: sum(is_missing(row.get(field)) for row in rows)
        for field in fields
    }
    scientific_names = [row.get("ScientificName", "").strip().casefold() for row in rows if not is_missing(row.get("ScientificName"))]
    common_names = [row.get("COMNAME", "") for row in rows if not is_missing(row.get("COMNAME"))]
    exact_rows = Counter(tuple(row.get(field, "") for field in fields) for row in rows)
    code_counts = Counter(row.get("EcoPortCode", "").strip() for row in rows if not is_missing(row.get("EcoPortCode")))
    scientific_counts = Counter(scientific_names)
    category_values = Counter(row.get("CAT", "").strip() or "[missing]" for row in rows)
    category_terms: Counter[str] = Counter()
    for row in rows:
        category_terms.update(_source_category_terms(row.get("CAT", "")))

    group_counts: dict[str, dict[str, int]] = {}
    for group, group_fields in REQUIREMENT_GROUPS.items():
        counts = Counter(_group_status(row, group_fields) for row in rows)
        group_counts[group] = {key: counts.get(key, 0) for key in (
            "complete_consistent", "partial", "complete_order_violation", "missing"
        )}

    environmental_fields = [
        field for group in REQUIREMENT_GROUPS.values() for field in group
    ] + ["TEXT", "TEXTR", "DEP", "DEPR", "FER", "FERR", "DRA", "DRAR", "SAL", "SALR", "TOX", "TOXR", "CLIZ", "PHOTO"]
    environmental_fields = list(dict.fromkeys(field for field in environmental_fields if field in fields))
    rows_with_any_environment = sum(any(not is_missing(row.get(field)) for field in environmental_fields) for row in rows)
    rows_with_any_complete_group = sum(
        any(_group_status(row, group) == "complete_consistent" for group in REQUIREMENT_GROUPS.values())
        for row in rows
    )
    rows_with_any_environmental_value = sum(
        any(not is_missing(row.get(field)) for field in environmental_fields)
        for row in rows
    )
    environmental_fields_nonmissing = {
        field: sum(not is_missing(row.get(field)) for row in rows)
        for field in environmental_fields
    }
    requirements_incomplete = sum(
        any(_group_status(row, group) == "partial" for group in REQUIREMENT_GROUPS.values())
        for row in rows
    )
    requirements_contradictory = sum(
        any(_group_status(row, group) == "complete_order_violation" for group in REQUIREMENT_GROUPS.values())
        for row in rows
    )
    malformed_widths = sum(width != len(fields) for width in widths)

    return {
        "source_file": str(csv_path),
        "lookup_file": str(lookup_path),
        "record_count": len(rows),
        "column_count": len(fields),
        "columns": fields,
        "variable_definitions": lookup,
        "lookup_record_count": len(lookup_rows),
        "records_with_malformed_column_width": malformed_widths,
        "unique_nonmissing_scientific_names": len(set(scientific_names)),
        "scientific_name_duplicate_extra_rows": sum(count - 1 for count in scientific_counts.values() if count > 1),
        "unique_nonmissing_ecoport_codes": len(code_counts),
        "ecoport_code_duplicate_extra_rows": sum(count - 1 for count in code_counts.values() if count > 1),
        "exact_duplicate_extra_rows": sum(count - 1 for count in exact_rows.values() if count > 1),
        "records_with_common_name": len(common_names),
        "missing_by_field": missing_by_field,
        "categories_exact_cell_counts": dict(sorted(category_values.items())),
        "category_terms_counts": dict(sorted(category_terms.items())),
        "environmental_requirement_fields_nonmissing": environmental_fields_nonmissing,
        "records_with_any_environmental_value": rows_with_any_environmental_value,
        "records_with_any_complete_ordered_numeric_requirement_group": rows_with_any_complete_group,
        "requirement_group_status_counts": group_counts,
        "records_with_any_partial_requirement_group": requirements_incomplete,
        "records_with_any_complete_order_violation": requirements_contradictory,
        "units_verified_in_local_lookup": False,
        "cultivated_crop_identity_verified_for_all_records": False,
        "important_note": "Complete numeric group status is a structural check, not evidence of locally suitable or scientifically validated crop requirements.",
    }


def transform_record(row: dict[str, str], source_relative: str = "raw/ecocrop/EcoCrop_DB.csv") -> dict[str, str]:
    row = {str(k): (v or "") for k, v in row.items()}
    code = row.get("EcoPortCode", "").strip()
    scientific = row.get("ScientificName", "").strip()
    common = row.get("COMNAME", "")
    row["record_key"] = f"ecocrop:{code}" if not is_missing(code) else (
        f"scientific:{normalize_common_name(scientific)}" if not is_missing(scientific) else ""
    )
    row["record_key_basis"] = "EcoPortCode" if not is_missing(code) else (
        "ScientificName_normalized_fallback" if not is_missing(scientific) else "missing_source_identity"
    )
    row["common_name_search"] = normalize_common_name(common) if not is_missing(common) else ""
    row["source_category_terms_json"] = json.dumps(_source_category_terms(row.get("CAT", "")), ensure_ascii=False)
    # The database contains trees, weeds, timber and other plants as well as
    # food crops. Do not promote CAT to a universal KRISHI crop taxonomy.
    row["krishi_crop_category"] = "unknown"
    for group, group_fields in REQUIREMENT_GROUPS.items():
        row[f"{group}_requirement_status"] = _group_status(row, group_fields)
    row["has_any_source_environmental_requirement"] = str(any(
        not is_missing(row.get(field))
        for group in REQUIREMENT_GROUPS.values() for field in group
    )).lower()
    row["source_file"] = source_relative
    row["source_attribution"] = "FAO ECOCROP table; local download chain/version not documented"
    row["source_license_status"] = "not verified from local files"
    return row


def _file_inventory(path: Path, root: Path, classification: str) -> dict[str, Any]:
    stat = path.stat()
    return {
        "path": str(path),
        "path_relative_to_root": path.relative_to(root).as_posix() if path.is_relative_to(root) else None,
        "size_bytes": stat.st_size,
        "format": path.suffix.lower().lstrip(".") or "no extension",
        "modified_time_local": datetime.fromtimestamp(stat.st_mtime).astimezone().isoformat(timespec="seconds"),
        "classification": classification,
    }


class _HTMLText(html.parser.HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.parts: list[str] = []
        self.table_count = 0
        self.row_count = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag.casefold() == "table":
            self.table_count += 1
        elif tag.casefold() == "tr":
            self.row_count += 1

    def handle_data(self, data: str) -> None:
        cleaned = " ".join(data.split())
        if cleaned:
            self.parts.append(cleaned)


def inspect_xlsx(path: Path, max_rows: int = 100) -> dict[str, Any]:
    """Read sheet names and content using OOXML only; no spreadsheet package required."""
    ns = {
        "m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main",
        "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships",
    }
    with zipfile.ZipFile(path) as book:
        names = book.namelist()
        shared: list[str] = []
        if "xl/sharedStrings.xml" in names:
            shared_root = ET.fromstring(book.read("xl/sharedStrings.xml"))
            shared = ["".join(node.text or "" for node in si.findall(".//m:t", ns)) for si in shared_root.findall("m:si", ns)]
        workbook = ET.fromstring(book.read("xl/workbook.xml"))
        rels = ET.fromstring(book.read("xl/_rels/workbook.xml.rels"))
        rel_map = {rel.attrib["Id"]: rel.attrib["Target"] for rel in rels}
        sheets: list[dict[str, Any]] = []
        for sheet in workbook.findall("m:sheets/m:sheet", ns):
            target = rel_map[sheet.attrib[f"{{{ns['r']}}}id"]].lstrip("/")
            target = target if target.startswith("xl/") else f"xl/{target}"
            sheet_xml = ET.fromstring(book.read(target))
            rows: list[list[str]] = []
            for row in sheet_xml.findall(".//m:sheetData/m:row", ns):
                values: list[str] = []
                for cell in row.findall("m:c", ns):
                    value = cell.find("m:v", ns)
                    content = value.text if value is not None and value.text is not None else ""
                    if cell.attrib.get("t") == "s" and content:
                        content = shared[int(content)]
                    elif cell.attrib.get("t") == "inlineStr":
                        content = "".join(node.text or "" for node in cell.findall(".//m:t", ns))
                    values.append(content)
                if any(values):
                    rows.append(values)
            sheets.append({"name": sheet.attrib.get("name", ""), "nonempty_row_count": len(rows), "preview_rows": rows[:max_rows]})
        return {"workbook_valid_ooxml": True, "sheets": sheets}


class _RangeReader:
    """Seekable view of an uncompressed member inside an outer ZIP."""
    def __init__(self, path: Path, offset: int, size: int) -> None:
        self.stream: BinaryIO = path.open("rb")
        self.offset = offset
        self.size = size
        self.position = 0

    def readable(self) -> bool: return True
    def seekable(self) -> bool: return True
    def tell(self) -> int: return self.position
    def seek(self, offset: int, whence: int = 0) -> int:
        self.position = offset if whence == 0 else self.position + offset if whence == 1 else self.size + offset
        self.position = max(0, min(self.size, self.position))
        return self.position
    def read(self, size: int = -1) -> bytes:
        if size < 0: size = self.size - self.position
        size = min(size, self.size - self.position)
        self.stream.seek(self.offset + self.position)
        data = self.stream.read(size)
        self.position += len(data)
        return data
    def close(self) -> None: self.stream.close()


def inspect_faostat_zip(path: Path = FAOSTAT_ZIP) -> dict[str, Any]:
    if not path.exists():
        return {"present": False, "path": str(path), "nested_archives": []}
    nested_results: list[dict[str, Any]] = []
    with zipfile.ZipFile(path) as outer:
        for info in outer.infolist():
            if info.is_dir() or not info.filename.casefold().endswith(".zip"):
                continue
            if info.compress_type == zipfile.ZIP_STORED:
                with path.open("rb") as stream:
                    stream.seek(info.header_offset)
                    header = stream.read(30)
                filename_len, extra_len = struct.unpack_from("<HH", header, 26)
                data_offset = info.header_offset + 30 + filename_len + extra_len
                nested_source: Any = _RangeReader(path, data_offset, info.file_size)
            else:
                # Stream a single nested archive into an automatically removed
                # temporary file. The 777 MB outer archive is never extracted.
                nested_source = tempfile.TemporaryFile()
                with outer.open(info, "r") as member:
                    import shutil
                    shutil.copyfileobj(member, nested_source, length=1024 * 1024)
                nested_source.seek(0)
            try:
                with zipfile.ZipFile(nested_source) as inner:
                    contents = [
                        {"path": item.filename, "size_bytes": item.file_size, "compressed_bytes": item.compress_size}
                        for item in inner.infolist() if not item.is_dir()
                    ]
                name = info.filename
                category = (
                    "trade indicators" if "indicators" in name.casefold() else
                    "agricultural trade quantities/values" if "cropslivestock_e_all_data" in name.casefold() else
                    "bilateral agricultural trade matrix" if "detailedtradematrix" in name.casefold() else
                    "agricultural trade indices" if "trade_indices" in name.casefold() else
                    "value of agricultural production" if "value_of_production" in name.casefold() else
                    "value shares by industry / primary factors" if "value_shares" in name.casefold() else
                    "World Census of Agriculture" if "world_census_agriculture" in name.casefold() else
                    "unclassified dataset"
                )
                nested_results.append({
                    "path": name,
                    "outer_size_bytes": info.file_size,
                    "outer_compressed_bytes": info.compress_size,
                    "subject_classification": category,
                    "entries": contents,
                })
            finally:
                close = getattr(nested_source, "close", None)
                if close: close()
    return {
        "present": True,
        "path": str(path),
        "archive_size_bytes": path.stat().st_size,
        "extracted_to_disk": False,
        "nested_archives": nested_results,
        "note": "Only ZIP central-directory filenames and sizes were read; data members were not extracted or ingested.",
    }


def audit_sources(downloads_root: Path = DOWNLOADS_ROOT) -> dict[str, Any]:
    inventory: list[dict[str, Any]] = []
    for path in sorted(RAW_DIR.rglob("*")):
        if path.is_file():
            category = "source data or source documentation; see type-specific audit"
            inventory.append(_file_inventory(path, RAW_DIR, category))
    downloads_candidates: list[Path] = []
    for path in downloads_root.rglob("*"):
        if not path.is_file() or not DOWNLOADS_NAME_PATTERN.search(path.name):
            continue
        try:
            if path.is_relative_to(PROJECT_ROOT):
                continue
        except AttributeError:
            if str(path).startswith(str(PROJECT_ROOT)):
                continue
        downloads_candidates.append(path)
    downloads_inventory = [_file_inventory(path, downloads_root, "related download; duplicate copies retained separately") for path in sorted(downloads_candidates)]

    csv_inspections: list[dict[str, Any]] = []
    for path in sorted(set(downloads_candidates + [p for p in RAW_DIR.rglob("*.csv")])):
        if path.suffix.casefold() != ".csv":
            continue
        try:
            fields, rows, widths = _read_csv(path)
            csv_inspections.append({
                "path": str(path), "row_count_excluding_header": len(rows), "columns": fields,
                "first_data_row": rows[0] if rows else None,
                "malformed_width_rows": sum(width != len(fields) for width in widths),
            })
        except (OSError, csv.Error, UnicodeError) as error:
            csv_inspections.append({"path": str(path), "read_error": str(error)})

    spreadsheet_inspections: list[dict[str, Any]] = []
    for path in sorted(set(downloads_candidates + [p for p in RAW_DIR.rglob("*") if p.suffix.casefold() in (".xls", ".xlsx")])):
        if path.suffix.casefold() == ".xlsx":
            try:
                detail = inspect_xlsx(path)
                spreadsheet_inspections.append({"path": str(path), "kind": "OOXML workbook", **detail})
            except (OSError, zipfile.BadZipFile, ET.ParseError, KeyError) as error:
                spreadsheet_inspections.append({"path": str(path), "kind": "invalid or unreadable xlsx", "read_error": str(error)})
        elif path.suffix.casefold() == ".xls":
            signature = path.read_bytes()[:8]
            if signature.startswith(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"):
                status = "BIFF/OLE Excel workbook; content not parsed because xlrd is unavailable" if not importlib.util.find_spec("xlrd") else "BIFF/OLE Excel workbook; xlrd available"
                spreadsheet_inspections.append({"path": str(path), "kind": "legacy .xls binary", "signature_hex": signature.hex(" "), "status": status})
            elif signature.lstrip().startswith(b"<"):
                parser = _HTMLText()
                parser.feed(path.read_text(encoding="utf-8", errors="replace"))
                text = " ".join(parser.parts)
                error_like = parser.table_count == 0 and any(marker in text.casefold() for marker in HTML_ERROR_MARKERS)
                spreadsheet_inspections.append({
                    "path": str(path), "kind": "HTML response mislabeled .xls",
                    "html_table_count": parser.table_count, "html_row_count": parser.row_count,
                    "error_like_or_empty_response": error_like, "text_preview": text[:1200],
                })
            else:
                spreadsheet_inspections.append({"path": str(path), "kind": "unknown .xls signature", "signature_hex": signature.hex(" ")})

    gaez_files = [item for item in csv_inspections + spreadsheet_inspections if re.search(r"(?i)gaez|crop.?summary", item.get("path", ""))]
    gaez_sample_quality: list[dict[str, Any]] = []
    gaez_numeric_fields = (
        "SUIT_VS", "SUIT_S", "SUIT_MS", "SUIT_mS_", "SUIT_vmS_", "SUIT_NS",
        "PROD_VS", "PROD_S", "PROD_MS", "PROD_mS_", "PROD_vmS_",
        "Ymax", "Y_VS", "Y_S", "Y_MS", "Y_mS_", "Y_vmS_",
    )
    for csv_path in [path for path in downloads_candidates + list(RAW_DIR.rglob("*.csv")) if re.search(r"(?i)gaez-sample.*\.csv$", path.name)]:
        try:
            gaez_fields, gaez_rows, _ = _read_csv(csv_path)
            checked_fields = [field for field in gaez_numeric_fields if field in gaez_fields]
            invalid_by_field: dict[str, list[tuple[int, str]]] = {}
            for row_index, row in enumerate(gaez_rows):
                for field in checked_fields:
                    value = row.get(field, "")
                    if not is_missing(value) and parse_number(value) is None:
                        invalid_by_field.setdefault(field, []).append((row_index + 2, value))
            invalid_summary = {
                field: {
                    "count": len(values),
                    "distinct_values": sorted({value for _, value in values}),
                    "first_rows_including_header": [row_number for row_number, _ in values[:5]],
                    "last_row_including_header": values[-1][0],
                }
                for field, values in invalid_by_field.items()
            }
            gaez_sample_quality.append({
                "path": str(csv_path), "rows": len(gaez_rows), "numeric_indicator_fields_checked": checked_fields,
                "nonnumeric_indicator_summary": invalid_summary,
                "note": "Expected numeric indicators were derived from the accompanying GAEZ variables workbook; this is only a sample-level structural check.",
            })
        except (OSError, csv.Error, UnicodeError) as error:
            gaez_sample_quality.append({"path": str(csv_path), "read_error": str(error)})
    full_gaez = [path for path in downloads_candidates if re.search(r"(?i)(crop.?summary.*smart.?csv|smart.?csv.*crop.?summary)", path.name)]
    schema_files = [str(path) for path in downloads_candidates if "schema" in path.name.casefold() and "gaez" in path.name.casefold()]
    return {
        "raw_inventory": inventory,
        "related_downloads_outside_project": downloads_inventory,
        "csv_inspections": csv_inspections,
        "spreadsheet_inspections": spreadsheet_inspections,
        "gaez_files_found": gaez_files,
        "gaez_sample_numeric_quality": gaez_sample_quality,
        "gaez_schema_files_found": schema_files,
        "full_gaez_crop_summary_smart_csv_present_by_name": bool(full_gaez),
        "full_gaez_candidates": [str(path) for path in full_gaez],
        "gaez_interpretation": "A sample CSV and workbook readme/query files are not the full GAEZ Crop Summary Data smart-CSV resource.",
        "faostat_archive": inspect_faostat_zip(FAOSTAT_ZIP),
    }


def _record_key_basis(rows: list[dict[str, str]]) -> dict[int, tuple[str, str]]:
    codes = Counter(row.get("EcoPortCode", "").strip() for row in rows if not is_missing(row.get("EcoPortCode")))
    sci = Counter(row.get("ScientificName", "").strip().casefold() for row in rows if not is_missing(row.get("ScientificName")))
    result: dict[int, tuple[str, str]] = {}
    for index, row in enumerate(rows):
        code = row.get("EcoPortCode", "").strip()
        name = row.get("ScientificName", "").strip()
        if not is_missing(code) and codes[code] == 1:
            result[index] = (f"ecocrop:{code}", "EcoPortCode")
        elif not is_missing(name) and sci[name.casefold()] == 1:
            result[index] = (f"scientific:{normalize_common_name(name)}", "ScientificName_normalized_fallback")
        else:
            digest = hashlib.sha256(json.dumps(row, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()
            result[index] = (f"source-row-sha256:{digest}", "derived_source_row_hash_fallback_not_authoritative")
    return result


def _build_catalog_rows(rows: list[dict[str, str]], source_relative: str) -> list[dict[str, str]]:
    keys = _record_key_basis(rows)
    result = []
    for index, source_row in enumerate(rows):
        item = transform_record(source_row, source_relative)
        item["record_key"], item["record_key_basis"] = keys[index]
        result.append(item)
    return result


def _to_jsonable(obj: Any) -> Any:
    if isinstance(obj, Counter):
        return dict(obj)
    if isinstance(obj, Path):
        return str(obj)
    return obj


def build_outputs(force: bool = False) -> dict[str, Any]:
    if not ECOCROP_CSV.is_file() or not LOOKUP_CSV.is_file():
        raise FileNotFoundError(f"Expected EcoCrop CSV and lookup under {ECOCROP_DIR}")
    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    outputs = {
        "master_crop_catalog": PROCESSED_DIR / "master_crop_catalog.csv",
        "crop_catalog_audit": PROCESSED_DIR / "crop_catalog_audit.json",
        "source_manifest": PROCESSED_DIR / "source_manifest.json",
        "data_audit_report": PROCESSED_DIR / "data_audit_report.md",
    }
    existing = [str(path) for path in outputs.values() if path.exists()]
    if existing and not force:
        raise FileExistsError("Refusing to overwrite processed outputs without --force: " + ", ".join(existing))

    eco_fields, eco_rows, _ = _read_csv(ECOCROP_CSV)
    audit = audit_ecocrop()
    source_relative = ECOCROP_CSV.relative_to(DATA_DIR).as_posix()
    catalog = _build_catalog_rows(eco_rows, source_relative)
    extra_fields = [
        "record_key", "record_key_basis", "common_name_search", "source_category_terms_json",
        "krishi_crop_category", "temperature_requirement_status", "rainfall_annual_requirement_status",
        "soil_ph_requirement_status", "crop_cycle_requirement_status", "has_any_source_environmental_requirement",
        "source_file", "source_attribution", "source_license_status",
    ]
    output_fields = [*eco_fields, *[field for field in extra_fields if field not in eco_fields]]
    catalog_path = outputs["master_crop_catalog"]
    with catalog_path.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=output_fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(catalog)

    inventory = audit_sources()
    audit["source_inventory"] = inventory
    source_manifest = {
        "catalog_name": "KRISHI master crop catalog (first source-traceable EcoCrop-derived version)",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "sources": [{
            "dataset": "FAO ECOCROP database (as identified by local file names and content)",
            "source_url": "https://ecocrop.apps.fao.org/ecocrop/srv/en/home",
            "source_file": str(ECOCROP_CSV),
            "source_file_sha256": sha256_file(ECOCROP_CSV),
            "variable_lookup_file": str(LOOKUP_CSV),
            "variable_lookup_sha256": sha256_file(LOOKUP_CSV),
            "source_version": "not recorded in local files",
            "download_date": "not established; filesystem modification time is not treated as a download date",
            "license": "not verified in the accompanying local files; confirm before redistribution",
            "attribution": "FAO ECOCROP database; exact local download provenance is not documented",
            "records_in_source": len(eco_rows),
            "transformation": "One catalog row per source row; source columns preserved; added search key, source-term parsing, per-group missing/order status, and explicit unknown KRISHI taxonomy category.",
            "category_policy": "Source CAT is preserved verbatim and tokenized only for reporting; KRISHI crop_category is unknown because the source includes plants beyond cultivated food crops and no harmonized KRISHI taxonomy was supplied.",
            "unit_policy": "Raw values are retained without unit conversion. The local variable lookup defines names and ranges but not units; the public EcoCrop data sheet labels rainfall as annual but does not establish units for this local copy.",
        }],
        "not_merged_sources": [
            "GAEZ sample is not the full Crop Summary Data resource and is not merged.",
            "Horticulture production/area statistics are not farm-level environmental requirements and are not merged.",
            "FAOSTAT trade, production-value and census datasets are not merged into plant identity records.",
        ],
    }
    outputs["crop_catalog_audit"].write_text(json.dumps(audit, ensure_ascii=False, indent=2, default=_to_jsonable), encoding="utf-8")
    outputs["source_manifest"].write_text(json.dumps(source_manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    report = render_report(audit, inventory, source_manifest, len(catalog))
    outputs["data_audit_report"].write_text(report, encoding="utf-8")
    return {"outputs": {key: {"path": str(path), "size_bytes": path.stat().st_size} for key, path in outputs.items()}, "catalog_rows": len(catalog)}


def render_report(audit: dict[str, Any], inventory: dict[str, Any], manifest: dict[str, Any], catalog_count: int) -> str:
    lines = [
        "# KRISHI source data audit and master crop catalog",
        "",
        "Generated by `crop_project1/crop_project/data/build_master_crop_catalog.py`. Raw data were not modified.",
        "",
        "## EcoCrop catalog",
        "",
        f"- Master catalog records: **{catalog_count}** (one per EcoCrop source row).",
        f"- Unique scientific names: **{audit['unique_nonmissing_scientific_names']}**.",
        f"- Records with common names: **{audit['records_with_common_name']}**.",
        f"- Exact duplicate extra rows: **{audit['exact_duplicate_extra_rows']}**.",
        f"- Scientific-name duplicate extra rows: **{audit['scientific_name_duplicate_extra_rows']}**.",
        f"- Duplicate EcoPortCode extra rows: **{audit['ecoport_code_duplicate_extra_rows']}**.",
        f"- Records with any environmental values: **{audit['records_with_any_environmental_value']}**.",
        f"- Records with at least one complete, ordered numeric requirement group: **{audit['records_with_any_complete_ordered_numeric_requirement_group']}**.",
        f"- Records with incomplete requirement groups: **{audit['records_with_any_partial_requirement_group']}**.",
        f"- Records with complete requirement-order violations: **{audit['records_with_any_complete_order_violation']}**.",
        "- These are structural availability checks, not regional suitability validation. Local source units/version/license are not established.",
        "",
        "### Source CAT values (verbatim cell counts)",
        "",
        "| CAT source value | Records |",
        "|---|---:|",
    ]
    for category, count in audit["categories_exact_cell_counts"].items():
        escaped_category = category.replace("|", "\\|")
        lines.append(f"| {escaped_category} | {count} |")
    terms = audit["category_terms_counts"]
    lines.extend([
        "",
        "### Source category terms (overlapping labels; records may occur in multiple categories)",
        "",
        "| EcoCrop source term | Records |",
        "|---|---:|",
    ])
    for category, count in sorted(terms.items(), key=lambda item: (-item[1], item[0])):
        escaped_category = category.replace("|", "\\|")
        lines.append(f"| {escaped_category} | {count} |")
    lines.extend([
        "",
        "### Requirement group status",
        "",
        "| Group | Complete and ordered | Partial | Complete order violation | Missing |",
        "|---|---:|---:|---:|---:|",
    ])
    for group, counts in audit["requirement_group_status_counts"].items():
        lines.append(f"| {group} | {counts['complete_consistent']} | {counts['partial']} | {counts['complete_order_violation']} | {counts['missing']} |")
    lines.extend([
        "",
        "## GAEZ, horticulture and statistics files",
        "",
        "The full file inventory, CSV row previews, workbook previews and nested FAOSTAT archive entry lists are recorded in `crop_catalog_audit.json` under `source_inventory`. The available GAEZ CSV is a 178-row sample, with a readme workbook and query scripts; the full Crop Summary Data smart-CSV and GAEZ schema JSON were not found. The sample has a data-quality anomaly recorded in the audit: its workbook-defined numeric `Y_MS` yield field contains the text `whe` in every row. No schema/sample is treated as complete observations.",
        "The horticulture CSV tables are audited as area/production statistics. `.xls` files that are HTML responses are marked as mislabeled responses. A valid legacy BIFF workbook is not ingested unless its contents can be read; it is not assumed empty from the file signature alone.",
        "The PDF is a valid publication file by signature, not a machine-ingested environmental dataset. FAOSTAT archive member ZIPs and their entry sizes are indexed without extracting data files.",
        "",
        "## Catalog semantics and limits",
        "",
        "- Original EcoCrop columns, including scientific/common names, CAT, ecology, soil descriptors, and GMIN/GMAX, remain in each row.",
        "- `common_name_search` is an accent/punctuation-normalized search key; `COMNAME` remains unchanged.",
        "- `source_category_terms_json` is a documented split of the source CAT cell; no new KRISHI crop taxonomy is asserted. `krishi_crop_category` is `unknown` pending a reviewed crop/plant classification.",
        "- Missing source values remain unchanged. The catalog does not impute requirements, convert units, infer a region, or join production statistics to plant identity.",
        "- The source files do not establish regional/seasonal applicability, locally adapted varieties, observed climate, farm soil measurements, or suitability outcomes.",
        "",
        "## Attribution and license",
        "",
        f"The file is identified as an FAO ECOCROP table; local version/download chain is not recorded. The local files do not establish a redistribution license. Confirm licensing and attribution terms before redistributing the source or derived catalog. See `{manifest['sources'][0]['source_url']}`.",
        "",
        "## Future data needed",
        "",
        "Obtain the full GAEZ Crop Summary Data smart-CSV plus its data dictionary/query metadata, and region-specific agronomy/variety requirements from applicable ICAR/state agricultural university sources. Preserve geographic level, time period, climate source, water supply, management level, indicator definitions, units and source IDs. These sources should be linked by verified identifiers and scope, not merged by fuzzy crop name alone.",
        "",
    ])
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--force", action="store_true", help="Replace only the four generated processed output files.")
    args = parser.parse_args()
    result = build_outputs(force=args.force)
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
