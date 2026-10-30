"""Traceable EcoCrop/GAEZ catalog reads; source fields remain unmodified."""

import csv
from functools import lru_cache
import json
import math
import re
import unicodedata
from pathlib import Path
try:
    from .environmental_screening import screen_crop_profile
except ImportError:
    from environmental_screening import screen_crop_profile


BASE_DIR = Path(__file__).resolve().parent
DEFAULT_CATALOG = BASE_DIR.parent / "data" / "processed" / "enriched_crop_catalog.csv"
DEFAULT_GAEZ = BASE_DIR.parent / "data" / "processed" / "gaez_india_crop_context.csv"
DEFAULT_CROSSWALK = BASE_DIR.parent / "data" / "processed" / "crop_source_crosswalk.csv"

REQUIRED_COLUMNS = {
    "record_key", "ScientificName", "COMNAME", "CAT", "source_category_terms_json",
    "krishi_crop_category", "source_attribution", "source_license_status",
    "temperature_requirement_status", "rainfall_annual_requirement_status",
    "soil_ph_requirement_status", "crop_cycle_requirement_status",
    "gaez_context_reference_ids_json",
}
REQUIREMENT_FIELDS = {
    "temperature": ("TMIN", "TOPMN", "TOPMX", "TMAX", "temperature_requirement_status"),
    "rainfall_annual": ("RMIN", "ROPMN", "ROPMX", "RMAX", "rainfall_annual_requirement_status"),
    "soil_ph": ("PHMIN", "PHOPMN", "PHOPMX", "PHMAX", "soil_ph_requirement_status"),
    "crop_cycle": ("GMIN", "GMAX", "crop_cycle_requirement_status"),
}
GROUP_STATUSES = {"complete_consistent", "partial", "complete_order_violation", "missing"}
CROP_CATEGORY_DEFINITIONS = [
    {"id": "cereals", "label": "Cereals and pseudocereals", "source_terms": ["cereals & pseudocereals"]},
    {"id": "pulses_legumes", "label": "Pulses and legumes", "source_terms": ["pulses (grain legumes)"]},
    {"id": "fruits_nuts", "label": "Fruits and nuts", "source_terms": ["fruits & nuts"]},
    {"id": "vegetables", "label": "Vegetables", "source_terms": ["vegetables"]},
    {"id": "roots_tubers", "label": "Roots and tubers", "source_terms": ["roots/tubers"]},
    {"id": "oilseeds", "label": "Oilseeds", "source_terms": []},
    {"id": "spices_condiments", "label": "Spices and condiments", "source_terms": []},
    {"id": "fibre", "label": "Fibre crops", "source_terms": []},
    {"id": "fodder", "label": "Fodder crops", "source_terms": ["forage/pasture"]},
    {"id": "plantation", "label": "Plantation crops", "source_terms": []},
    {"id": "other", "label": "Other source-tagged plants", "source_terms": ["other"]},
]
CATEGORY_BY_ID = {item["id"]: item for item in CROP_CATEGORY_DEFINITIONS}
SOURCE_TERM_TO_CATEGORY = {
    term.casefold(): definition["id"]
    for definition in CROP_CATEGORY_DEFINITIONS
    for term in definition["source_terms"]
}
CATEGORICAL_REQUIREMENT_FIELDS = {
    "soil_texture": {"optimal": "TEXT", "absolute": "TEXTR", "unit": "source category"},
    "drainage": {"optimal": "DRA", "absolute": "DRAR", "unit": "source category"},
}


class CatalogError(Exception):
    """Raised when the on-disk catalog cannot satisfy its documented schema."""


def normalize_name(value):
    value = unicodedata.normalize("NFKD", str(value or "")).encode("ascii", "ignore").decode("ascii")
    return re.sub(r"[^a-z0-9]+", " ", value.casefold()).strip()


def _json_list(value, field, row_number):
    try:
        parsed = json.loads(value or "[]")
    except (TypeError, json.JSONDecodeError) as error:
        raise CatalogError(f"Malformed {field} JSON at catalog row {row_number}.") from error
    if not isinstance(parsed, list) or any(not isinstance(item, str) for item in parsed):
        raise CatalogError(f"Malformed {field} value at catalog row {row_number}.")
    return parsed


@lru_cache(maxsize=8)
def _read_table_cached(path_string, modified_ns, file_size, required_columns_tuple, name):
    path = Path(path_string)
    required_columns = set(required_columns_tuple)
    if not path.is_file():
        raise CatalogError(f"Required {name} file is missing.")
    try:
        with path.open(encoding="utf-8-sig", newline="") as stream:
            reader = csv.DictReader(stream)
            fields = set(reader.fieldnames or [])
            missing = required_columns - fields
            if missing:
                raise CatalogError(f"{name} file is missing required columns: {', '.join(sorted(missing))}.")
            rows = []
            for row_number, row in enumerate(reader, start=2):
                if None in row or not row.get("record_key", "").strip():
                    raise CatalogError(f"Malformed {name} record at row {row_number}.")
                rows.append(row)
    except (OSError, UnicodeError, csv.Error) as error:
        raise CatalogError(f"Could not read the {name} file.") from error
    keys = [row.get("record_key", "") for row in rows]
    if len(keys) != len(set(keys)):
        raise CatalogError(f"The {name} file contains duplicate record keys.")
    return rows


def _read_table(path, required_columns, name):
    path = Path(path)
    try:
        stat = path.stat()
    except OSError as error:
        raise CatalogError(f"Required {name} file is missing or unreadable.") from error
    return _read_table_cached(str(path.resolve()), stat.st_mtime_ns, stat.st_size, tuple(sorted(required_columns)), name)


def _number_or_none(value):
    if value is None or str(value).strip().casefold() in {"", "na", "n/a", "null"}:
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def _requirement_profile(row):
    result = {}
    for group, fields in REQUIREMENT_FIELDS.items():
        *value_fields, status_field = fields
        result[group] = {
            "source_status": row.get(status_field, "missing"),
            "source_values": {field: row.get(field, "") for field in value_fields},
            "units_verified": group == "soil_ph",
            "unit_note": (
                "pH-scale values; the local lookup defines these as soil pH constraints."
                if group == "soil_ph" else
                "Units are not established by the local EcoCrop lookup; this group is not used for numerical screening."
            ),
        }
    for group, fields in CATEGORICAL_REQUIREMENT_FIELDS.items():
        optimal = (row.get(fields["optimal"]) or "").strip()
        absolute = (row.get(fields["absolute"]) or "").strip()
        has_optimal = optimal.casefold() not in {"", "na", "n/a", "null"}
        has_absolute = absolute.casefold() not in {"", "na", "n/a", "null"}
        result[group] = {
            "source_status": "complete_consistent" if has_optimal and has_absolute else "partial" if has_optimal or has_absolute else "missing",
            "source_values": {fields["optimal"]: optimal, fields["absolute"]: absolute},
            "units_verified": None,
            "semantics_verified": True,
            "unit_note": "The EcoCrop variable lookup defines optimal and absolute categorical descriptors; exact source terms are retained.",
        }
    return result


def _crosswalk_rows(path):
    if not path.is_file():
        return {}
    try:
        with path.open(encoding="utf-8-sig", newline="") as stream:
            reader = csv.DictReader(stream)
            if not {"gaez_source_row_id", "ecocrop_match_status"}.issubset(reader.fieldnames or []):
                raise CatalogError("Crop crosswalk is missing required columns.")
            return {row["gaez_source_row_id"]: row.get("ecocrop_match_status", "") for row in reader}
    except (OSError, UnicodeError, csv.Error) as error:
        raise CatalogError("Could not read the crop crosswalk.") from error


def _gaez_rows(path):
    if not path.is_file():
        return {}
    try:
        with path.open(encoding="utf-8-sig", newline="") as stream:
            reader = csv.DictReader(stream)
            required = {"gaez_source_row_id", "Crop", "country", "climate_data_source", "ssp", "time_period", "water_input", "geographic_level"}
            if not required.issubset(reader.fieldnames or []):
                raise CatalogError("GAEZ context is missing required columns.")
            rows = {}
            for row in reader:
                rows[row["gaez_source_row_id"]] = row
            return rows
    except (OSError, UnicodeError, csv.Error) as error:
        raise CatalogError("Could not read GAEZ context.") from error


def _model_match(row, model_classes):
    if model_classes is None or len(model_classes) == 0:
        return {"supported": False, "method": "model_classes_unavailable"}
    labels = {normalize_name(label): str(label) for label in model_classes}
    aliases = [row.get("ScientificName", "")]
    aliases.extend(re.split(r"[,;|]", row.get("COMNAME", "")))
    aliases.extend(re.split(r"[,;|]", row.get("SYNO", "")))
    for alias in aliases:
        normalized = normalize_name(alias)
        if normalized in labels:
            return {"supported": True, "label": labels[normalized], "method": "exact_source_name"}
    return {"supported": False, "method": "no_exact_model_label_match"}


def _completeness(row):
    statuses = [row.get(fields[-1], "missing") for fields in REQUIREMENT_FIELDS.values()]
    if all(status == "complete_consistent" for status in statuses):
        return "complete_source_fields"
    if all(status == "missing" for status in statuses):
        return "no_source_requirement_fields"
    return "partial_source_fields"


def _gaez_context(row, contexts, crosswalk):
    refs = _json_list(row.get("gaez_context_reference_ids_json", "[]"), "GAEZ references", 0)
    linked = []
    for reference in refs:
        source = contexts.get(reference)
        if source is None:
            raise CatalogError(f"Catalog GAEZ reference {reference} does not resolve.")
        def numeric_fields(names):
            return {name: _number_or_none(source.get(name)) for name in names}
        linked.append({
            "source_row_id": reference,
            "crop_name": source.get("Crop", ""),
            "country": source.get("country", ""),
            "geographic_level": source.get("geographic_level", ""),
            "climate_data_source": source.get("climate_data_source", ""),
            "scenario": source.get("ssp", ""),
            "time_period": source.get("time_period", ""),
            "land_cover": source.get("LC", ""),
            "exclusion": source.get("EXC", ""),
            "aez": source.get("AEZ", ""),
            "water_management": source.get("water_input", ""),
            "suitability_area_km2": numeric_fields(["EXTENTS", "SUIT_VS", "SUIT_S", "SUIT_MS", "SUIT_mS_", "SUIT_vmS_", "SUIT_NS"]),
            "potential_production_1000_tons": numeric_fields(["PROD_VS", "PROD_S", "PROD_MS", "PROD_mS_", "PROD_vmS_"]),
            "attainable_yield_kg_per_ha": numeric_fields(["Ymax", "Y_VS", "Y_S", "Y_MS", "Y_mS_", "Y_vmS_"]),
            "suitability_context_only": True,
            "crop_identity_crosswalk_status": crosswalk.get(reference, "unknown"),
            "attribution": source.get("attribution", ""),
            "source_url": source.get("source_url", ""),
            "license": source.get("license", ""),
        })
    return linked


def _public_profile(row, contexts, crosswalk, model_classes):
    categories = _json_list(row.get("source_category_terms_json", "[]"), "source categories", 0)
    gaez = _gaez_context(row, contexts, crosswalk)
    krishi_categories = sorted({SOURCE_TERM_TO_CATEGORY[term.casefold()] for term in categories if term.casefold() in SOURCE_TERM_TO_CATEGORY})
    return {
        "record_key": row.get("record_key", ""),
        "record_key_basis": row.get("record_key_basis", ""),
        "ecoport_code": row.get("EcoPortCode", "") or None,
        "common_name": row.get("COMNAME", "") or None,
        "scientific_name": row.get("ScientificName", "") or None,
        "synonyms": row.get("SYNO", "") or None,
        "source_category_terms": categories,
        "krishi_category": krishi_categories[0] if len(krishi_categories) == 1 else "unknown",
        "krishi_categories": krishi_categories,
        "category_mapping": {
            "status": "exact_source_term_mapping" if krishi_categories else "unmapped",
            "categories": krishi_categories,
            "method": "Exact EcoCrop CAT term mapping only; overlapping source terms may map to multiple KRISHI categories. No name-based or fuzzy crop classification is applied.",
        },
        "model_coverage": _model_match(row, model_classes),
        "environmental_requirements": _requirement_profile(row),
        "data_completeness": _completeness(row),
        "has_source_environmental_requirements": row.get("has_any_source_environmental_requirement", "false").casefold() == "true",
        "gaez_context": gaez,
        "planting_window": {"status": "not_assessed", "reason": "No verified region-specific crop calendar is configured."},
        "source": {
            "file": row.get("source_file", ""),
            "attribution": row.get("source_attribution", ""),
            "license_status": row.get("source_license_status", ""),
        },
        "limitations": [
            "EcoCrop source categories overlap and are not a KRISHI crop taxonomy.",
            "EcoCrop units and local download provenance are not verified in the project files.",
            "Catalog presence does not establish cultivation status, regional suitability or model support.",
            "GAEZ context is country-level historical context under its recorded scenario and management settings, not farm-level suitability.",
        ],
    }


def exact_common_name_matches(records, crop_name):
    target = normalize_name(crop_name)
    if not target:
        return []
    matches = []
    for row in records:
        aliases = [normalize_name(part) for part in re.split(r"[,;|]", row.get("COMNAME", ""))]
        if target in aliases:
            matches.append(row)
    return matches


def catalog_response(params, catalog_path=DEFAULT_CATALOG, gaez_path=DEFAULT_GAEZ, crosswalk_path=DEFAULT_CROSSWALK,
                     model_classes=()):
    rows = _read_table(Path(catalog_path), REQUIRED_COLUMNS, "crop catalog")
    contexts = _gaez_rows(Path(gaez_path))
    crosswalk = _crosswalk_rows(Path(crosswalk_path))
    profiles = [_public_profile(row, contexts, crosswalk, model_classes) for row in rows]

    query = (params.get("q") or "").strip().casefold()
    category = (params.get("category") or "").strip().casefold()
    source_category = (params.get("source_category") or "").strip().casefold()
    scientific = normalize_name(params.get("scientific_name") or "")
    completeness = (params.get("completeness") or "").strip().casefold()
    requirement = (params.get("requirement") or "").strip().casefold()
    gaez_country = (params.get("gaez_country") or "").strip().casefold()
    if completeness not in {"", "complete_source_fields", "partial_source_fields", "no_source_requirement_fields"}:
        raise ValueError("Unsupported completeness filter.")
    if requirement and requirement not in (*REQUIREMENT_FIELDS, *CATEGORICAL_REQUIREMENT_FIELDS):
        raise ValueError("Unsupported environmental requirement filter.")
    all_source_categories = {term.casefold() for profile in profiles for term in profile["source_category_terms"]}
    legacy_source_category = category if category in all_source_categories and category not in CATEGORY_BY_ID else ""
    if category and category != "all" and not legacy_source_category and category not in CATEGORY_BY_ID:
        raise ValueError("Unsupported EcoCrop source category.")
    if source_category and source_category not in all_source_categories:
        raise ValueError("Unsupported EcoCrop source category.")

    filtered = []
    raw_by_key = {row["record_key"]: row for row in rows}
    for profile in profiles:
        raw = raw_by_key[profile["record_key"]]
        haystack = " ".join([raw.get("COMNAME", ""), raw.get("ScientificName", ""), raw.get("SYNO", "")]).casefold()
        if query and query not in haystack:
            continue
        if scientific and scientific not in normalize_name(raw.get("ScientificName", "")):
            continue
        if legacy_source_category and legacy_source_category not in [term.casefold() for term in profile["source_category_terms"]]:
            continue
        if category in CATEGORY_BY_ID and category != "all" and category not in profile["krishi_categories"]:
            continue
        if source_category and source_category not in [term.casefold() for term in profile["source_category_terms"]]:
            continue
        if completeness and profile["data_completeness"] != completeness:
            continue
        if requirement and profile["environmental_requirements"][requirement]["source_status"] == "missing":
            continue
        if gaez_country and not any(context["country"].casefold() == gaez_country for context in profile["gaez_context"]):
            continue
        filtered.append(profile)

    try:
        page = int(params.get("page", 1))
        page_size = int(params.get("page_size", 50))
    except (TypeError, ValueError) as error:
        raise ValueError("Page and page_size must be integers.") from error
    if page < 1 or page_size < 1 or page_size > 100:
        raise ValueError("Page must be positive and page_size must be between 1 and 100.")
    start = (page - 1) * page_size
    available_categories = sorted({term for profile in profiles for term in profile["source_category_terms"]}, key=str.casefold)
    krishi_category_options = []
    for definition in CROP_CATEGORY_DEFINITIONS:
        count = sum(definition["id"] in profile["krishi_categories"] for profile in profiles)
        krishi_category_options.append({**definition, "record_count": count, "available": count > 0})
    available_countries = sorted({context["country"] for profile in profiles for context in profile["gaez_context"] if context["country"]}, key=str.casefold)
    crosswalk_counts = {status: 0 for status in ("verified_alias", "ambiguous", "requires_review", "unmatched")}
    for status in crosswalk.values():
        if status in crosswalk_counts:
            crosswalk_counts[status] += 1
    page_items = filtered[start:start + page_size]
    return {
        "schema_version": "1.0",
        "items": page_items,
        "pagination": {"page": page, "page_size": page_size, "total": len(filtered), "pages": math.ceil(len(filtered) / page_size)},
        "filters": {
            "q": query,
            "category": category,
            "source_category": source_category or legacy_source_category,
            "scientific_name": params.get("scientific_name", ""),
            "completeness": completeness,
            "requirement": requirement,
            "gaez_country": gaez_country,
            "available_source_categories": available_categories,
            "available_krishi_categories": krishi_category_options,
            "available_environmental_requirements": [*REQUIREMENT_FIELDS, *CATEGORICAL_REQUIREMENT_FIELDS],
            "available_gaez_countries": available_countries,
        },
        "crosswalk_summary": crosswalk_counts,
        "limitations": ["Results use source-authoritative EcoCrop values and explicitly linked GAEZ context; no fuzzy name join is performed.", "A catalog entry is not automatically an agronomic recommendation or a Random Forest class."],
    }


def contextual_candidate_response(filters, farm_context, measurements, measurement_sources, catalog_path=DEFAULT_CATALOG,
                                 gaez_path=DEFAULT_GAEZ, crosswalk_path=DEFAULT_CROSSWALK, model_classes=()):
    """Return the selected category's source-backed catalog pool with transparent per-record screening."""
    result = catalog_response(filters, catalog_path, gaez_path, crosswalk_path, model_classes)
    context = farm_context if isinstance(farm_context, dict) else {}
    measurements = measurements if isinstance(measurements, dict) else {}
    measurement_sources = measurement_sources if isinstance(measurement_sources, dict) else {}
    country = str(context.get("country") or "").strip()
    state = str(context.get("state") or "").strip()
    district = str(context.get("district") or "").strip()
    annotated = []
    for profile in result["items"]:
        assessment = screen_crop_profile(profile, measurements, measurement_sources)
        linked_context = [entry for entry in profile["gaez_context"] if country and entry["country"].casefold() == country.casefold()]
        profile = dict(profile)
        profile["farm_context_assessment"] = assessment
        profile["regional_context"] = {
            "selected_country": country or None,
            "selected_state": state or None,
            "selected_district": district or None,
            "assessment_status": "not_assessed",
            "country_aggregate_context": linked_context,
            "reason": "No state-, district-, farm- or planting-calendar-level crop requirements are configured. Linked GAEZ records, if any, remain country-level historical context and do not filter or rank this crop.",
        }
        profile["water_context"] = {
            "availability_entered": context.get("water_availability") or "unknown",
            "assessment_status": "not_assessed",
            "reason": "No crop-specific water requirement or validated local water rule is available for this profile.",
        }
        annotated.append(profile)
    result["items"] = annotated
    result["farm_context"] = {
        "country": country or None,
        "state": state or None,
        "district": district or None,
        "soil_visual_class": context.get("soil_visual_class") or None,
        "soil_texture": context.get("soil_texture") or None,
        "drainage": context.get("drainage") or None,
        "water_availability": context.get("water_availability") or "unknown",
        "planting_window": {"status": "not_assessed", "reason": "No verified regional crop calendar is available; the current date is not used to invent a planting window."},
    }
    result["candidate_pool"] = {
        "type": "catalog_category_membership",
        "selected_category": result["filters"]["category"] or "all",
        "ordering": "source catalog order; no suitability score or ranking is applied",
        "limitations": ["EcoCrop entries are plant records; not every entry is verified as a cultivated crop.", "Farm-context statuses are field-level screening outputs, not recommendations or success probabilities."],
    }
    return result


def load_profile(record_key, catalog_path=DEFAULT_CATALOG, gaez_path=DEFAULT_GAEZ, crosswalk_path=DEFAULT_CROSSWALK, model_classes=()):
    rows = _read_table(Path(catalog_path), REQUIRED_COLUMNS, "crop catalog")
    row = next((item for item in rows if item.get("record_key") == record_key), None)
    if row is None:
        return None
    return _public_profile(row, _gaez_rows(Path(gaez_path)), _crosswalk_rows(Path(crosswalk_path)), model_classes)


def model_candidate_profile(crop_name, model_classes=(), catalog_path=DEFAULT_CATALOG, gaez_path=DEFAULT_GAEZ, crosswalk_path=DEFAULT_CROSSWALK):
    rows = _read_table(Path(catalog_path), REQUIRED_COLUMNS, "crop catalog")
    matches = exact_common_name_matches(rows, crop_name)
    if not matches:
        return {"status": "unmatched", "profiles": []}
    contexts = _gaez_rows(Path(gaez_path))
    crosswalk = _crosswalk_rows(Path(crosswalk_path))
    profiles = [_public_profile(row, contexts, crosswalk, model_classes) for row in matches]
    return {"status": "exact" if len(profiles) == 1 else "ambiguous", "profiles": profiles}
