"""Validate GAEZ India crop context and connect it conservatively to EcoCrop.

Standard-library only. Raw inputs are read-only; this does not train a model.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import re
import unicodedata
from collections import Counter
from datetime import datetime, timezone
from difflib import SequenceMatcher
from pathlib import Path
from typing import Any


DATA_DIR = Path(__file__).resolve().parent
RAW_DIR = DATA_DIR / "raw"
PROCESSED_DIR = DATA_DIR / "processed"
GAEZ_CSV = RAW_DIR / "gaez" / "gaez_crop_summary_india_historical.csv"
GAEZ_DOC = RAW_DIR / "gaez" / "gaezv5_cropsummarydata_readme.xlsx"
ECO_CSV = RAW_DIR / "ecocrop" / "EcoCrop_DB.csv"
ECO_LOOKUP = RAW_DIR / "ecocrop" / "Ecocrop_variable_lookup.csv"
MASTER_CATALOG = PROCESSED_DIR / "master_crop_catalog.csv"
MANIFEST = PROCESSED_DIR / "source_manifest.json"
AUDIT = PROCESSED_DIR / "crop_catalog_audit.json"
REPORT = PROCESSED_DIR / "data_audit_report.md"
HORT_CSVS = (
    RAW_DIR / "horticulture" / "Table_9.5-All_india_Horticulture.csv",
    RAW_DIR / "horticulture" / "Table_9.5-State_wise_Horticulture.csv",
)
MODEL_TRAINING_CSV = DATA_DIR.parent / "crop_recommendation" / "Crop_recommendation.csv"

GAEZ_REQUIRED = (
    "iso3", "country", "LC", "EXC", "AEZ", "Crop", "climate_data_source", "ssp",
    "time_period", "water_input", "geographic_level", "EXTENTS", "SUIT_VS", "SUIT_S",
    "SUIT_MS", "SUIT_mS_", "SUIT_vmS_", "SUIT_NS", "PROD_VS", "PROD_S", "PROD_MS",
    "PROD_mS_", "PROD_vmS_", "Ymax", "Y_VS", "Y_S", "Y_MS", "Y_mS_", "Y_vmS_",
)
AREA_FIELDS = ("SUIT_VS", "SUIT_S", "SUIT_MS", "SUIT_mS_", "SUIT_vmS_", "SUIT_NS")
NUMERIC_FIELDS = (
    "EXTENTS", *AREA_FIELDS, "PROD_VS", "PROD_S", "PROD_MS", "PROD_mS_", "PROD_vmS_",
    "Ymax", "Y_VS", "Y_S", "Y_MS", "Y_mS_", "Y_vmS_",
)
GAEZ_UNITS = {
    "EXTENTS": {"unit": "km2", "definition": "Total land in LC/EXC/AEZ class"},
    **{field: {"unit": "km2", "definition": f"Area in GAEZ suitability class {label}"} for field, label in zip(AREA_FIELDS, ("very suitable", "suitable", "moderately suitable", "marginally suitable", "very marginally suitable", "not suitable"))},
    **{field: {"unit": "1000 tons", "definition": f"Potential production from {label} land"} for field, label in zip(("PROD_VS", "PROD_S", "PROD_MS", "PROD_mS_", "PROD_vmS_"), ("very suitable", "suitable", "moderately suitable", "marginally suitable", "very marginally suitable"))},
    **{field: {"unit": "kg.ha-1", "definition": f"Average/maximum yield for {label}"} for field, label in zip(("Ymax", "Y_VS", "Y_S", "Y_MS", "Y_mS_", "Y_vmS_"), ("highest occurring average class", "very suitable", "suitable", "moderately suitable", "marginally suitable", "very marginally suitable"))},
}
FAO_CATALOG_URL = "https://data.fao.org/catalog/dataset/crop-summary-gaez"
GAEZ_DOC_URL = "https://github.com/un-fao/gaezv5/wiki"
LICENSE = "CC BY 4.0 (FAO catalog metadata for the GAEZ v5 Crop Summary Data resource)"
ATTRIBUTION = "FAO and IIASA, GAEZ v5 Crop Summary Data, https://data.fao.org/catalog/dataset/crop-summary-gaez, CC BY 4.0"
LIMITATION = (
    "Country-level GAEZ summary under the recorded climate, land-cover, exclusion, AEZ, water and management settings; "
    "not a farm-level observation, field soil test, local forecast, or planting-date-specific recommendation."
)
MANUAL_REVIEW_NAMES = {"dryland rice", "wetland rice", "silage maize", "phaseolus bean", "biomass sorghum"}
GAEZ_SECTION_MARKER = "<!-- GAEZ_CONTEXT_AUDIT_START -->"
GAEZ_KEY_FIELDS = (
    "iso3", "LC", "EXC", "AEZ", "Crop", "climate_data_source", "ssp", "time_period", "water_input", "geographic_level",
)


def read_csv(path: Path) -> tuple[list[str], list[dict[str, str]]]:
    raw = path.read_bytes()
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = raw.decode("cp1252")
    import io
    reader = csv.DictReader(io.StringIO(text, newline=""))
    fields = list(reader.fieldnames or [])
    return fields, [{key: value or "" for key, value in row.items() if key is not None} for row in reader]


def norm(value: str) -> str:
    ascii_text = unicodedata.normalize("NFKD", value).encode("ascii", "ignore").decode("ascii")
    return re.sub(r"[^a-z0-9]+", " ", ascii_text.casefold()).strip()


def alias_terms(value: str) -> list[str]:
    return [norm(part) for part in re.split(r"[;,|]", value or "") if norm(part)]


def number(value: str) -> float | None:
    try:
        parsed = float(value)
    except (TypeError, ValueError):
        return None
    return parsed if math.isfinite(parsed) else None


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def gaez_source_row_id(row: dict[str, str]) -> str:
    """Local deterministic key over the full GAEZ query/grain dimensions."""
    key = [row.get(field, "") for field in GAEZ_KEY_FIELDS]
    return "gaez-row:" + hashlib.sha256(json.dumps(key, ensure_ascii=False).encode("utf-8")).hexdigest()[:20]


def audit_gaez(fields: list[str], rows: list[dict[str, str]]) -> dict[str, Any]:
    missing_required = [field for field in GAEZ_REQUIRED if field not in fields]
    if missing_required:
        raise ValueError(f"GAEZ export is missing required documented columns: {missing_required}")
    crop_counts = Counter(row["Crop"].strip() for row in rows)
    invalid_cells: list[dict[str, Any]] = []
    missing_cells: Counter[str] = Counter()
    minima: dict[str, float] = {}
    maxima: dict[str, float] = {}
    negative_values: list[dict[str, Any]] = []
    area_checks: list[dict[str, Any]] = []
    for line_number, row in enumerate(rows, start=2):
        parsed: dict[str, float] = {}
        for field in NUMERIC_FIELDS:
            value = row.get(field, "").strip()
            if not value:
                missing_cells[field] += 1
                continue
            parsed_value = number(value)
            if parsed_value is None:
                invalid_cells.append({"csv_row": line_number, "field": field, "value": value})
                continue
            parsed[field] = parsed_value
            minima[field] = min(minima.get(field, parsed_value), parsed_value)
            maxima[field] = max(maxima.get(field, parsed_value), parsed_value)
            if parsed_value < 0:
                negative_values.append({"csv_row": line_number, "field": field, "value": parsed_value})
        if "EXTENTS" in parsed and all(field in parsed for field in AREA_FIELDS):
            extent = parsed["EXTENTS"]
            area_sum = sum(parsed[field] for field in AREA_FIELDS)
            delta = area_sum - extent
            # Audit tolerance is deliberately explicit; it is not claimed as a source rule.
            tolerance = max(1.0, extent * 0.0001)
            area_checks.append({
                "crop": row["Crop"], "extent_km2": extent, "suitability_area_sum_km2": area_sum,
                "difference_km2": delta, "relative_difference": delta / extent if extent else None,
                "tolerance_km2": tolerance, "within_audit_tolerance": abs(delta) <= tolerance,
            })
    duplicate_crops = {crop: count for crop, count in crop_counts.items() if count > 1}
    duplicate_rows = len(rows) - len({tuple(row.get(field, "") for field in fields) for row in rows})
    metadata_dimensions = (
        "iso3", "country", "LC", "EXC", "AEZ", "climate_data_source", "ssp", "time_period", "water_input", "geographic_level",
    )
    dimension_values = {field: sorted({row.get(field, "") for row in rows}) for field in metadata_dimensions}
    return {
        "row_count": len(rows), "column_count": len(fields), "columns": fields,
        "unique_crop_count": len(crop_counts), "crop_names": sorted(crop_counts),
        "duplicate_crop_names": duplicate_crops, "exact_duplicate_extra_rows": duplicate_rows,
        "metadata_dimension_values": dimension_values,
        "numeric_fields_checked": list(NUMERIC_FIELDS), "numeric_missing_by_field": {field: missing_cells.get(field, 0) for field in NUMERIC_FIELDS},
        "nonnumeric_or_nonfinite_cells": invalid_cells, "negative_numeric_cells": negative_values,
        "numeric_minima": minima, "numeric_maxima": maxima,
        "suitability_area_partition": {
            "fields": list(AREA_FIELDS), "extent_field": "EXTENTS", "audit_tolerance": "max(1 km2, 0.01% of EXTENTS)",
            "rows_checked": len(area_checks), "rows_within_tolerance": sum(item["within_audit_tolerance"] for item in area_checks),
            "rows_outside_tolerance": [item for item in area_checks if not item["within_audit_tolerance"]],
            "maximum_absolute_relative_difference": max((abs(item["relative_difference"]) for item in area_checks if item["relative_difference"] is not None), default=0),
            "row_checks": area_checks,
            "interpretation": "Audit-only partition check using the documented area-class fields; 0.01% is an explicit validation tolerance, not a GAEZ-published rounding rule.",
        },
    }


def get_model_labels() -> list[str]:
    if not MODEL_TRAINING_CSV.is_file():
        return []
    fields, rows = read_csv(MODEL_TRAINING_CSV)
    target = next((field for field in ("label", "crop", "Crop") if field in fields), None)
    return sorted({row[target].strip() for row in rows if target and row.get(target, "").strip()})


def get_horticulture_labels() -> list[dict[str, str]]:
    labels: dict[str, dict[str, str]] = {}
    for path in HORT_CSVS:
        if not path.is_file():
            continue
        fields, _ = read_csv(path)
        for field in fields:
            match = re.match(r"^(.+?)-Area(?:-|$)", field, flags=re.IGNORECASE)
            if match and norm(match.group(1)) not in {"others", "total"}:
                name = match.group(1).strip()
                labels.setdefault(norm(name), {"name": name, "sources": []})["sources"].append(path.name)
    return list(labels.values())


def build_crosswalk(gaez_rows: list[dict[str, str]], eco_rows: list[dict[str, str]], model_labels: list[str], horticulture_labels: list[dict[str, Any]]) -> list[dict[str, str]]:
    eco_alias_index: dict[str, list[dict[str, str]]] = {}
    for eco in eco_rows:
        identity = {
            "record_key": eco.get("record_key", ""),
            "record_key_basis": eco.get("record_key_basis", ""),
            "EcoPortCode": eco.get("EcoPortCode", ""),
            "ScientificName": eco.get("ScientificName", ""),
            "COMNAME": eco.get("COMNAME", ""),
            "SYNO": eco.get("SYNO", ""),
        }
        aliases = {norm(eco.get("ScientificName", "")), *alias_terms(eco.get("COMNAME", "")), *alias_terms(eco.get("SYNO", ""))}
        for alias in aliases - {""}:
            eco_alias_index.setdefault(alias, []).append(identity)
    model_index = {norm(label): label for label in model_labels}
    horticulture_index: dict[str, list[dict[str, Any]]] = {}
    for item in horticulture_labels:
        horticulture_index.setdefault(norm(item["name"]), []).append(item)

    output: list[dict[str, str]] = []
    for gaez in gaez_rows:
        crop_name = gaez["Crop"].strip()
        normalized = norm(crop_name)
        candidates = eco_alias_index.get(normalized, [])
        status, method, canonical = "unmatched", "no_exact_source_name_or_alias", ""
        matched_alias_field = ""
        evidence = "No exact scientific name, complete common-name term, or synonym term matched EcoCrop. No fuzzy join was performed."
        candidate_names = sorted({candidate["ScientificName"] for candidate in candidates})
        if normalized in MANUAL_REVIEW_NAMES:
            status, method = "requires_review", "protected_crop_or_variant_name_requires_manual_resolution"
            evidence = "This GAEZ crop denotes a crop group, variant, or management-specific type; it was intentionally not linked to a broader EcoCrop identity."
        elif len(candidate_names) > 1:
            status, method = "ambiguous", "exact_full_alias_matches_multiple_scientific_identities"
            evidence = "The exact source alias resolves to multiple EcoCrop scientific identities; no identity was selected."
        elif len(candidate_names) == 1:
            candidate = next(item for item in candidates if item["ScientificName"] == candidate_names[0])
            canonical = candidate["record_key"]
            if norm(candidate["ScientificName"]) == normalized:
                status, method, matched_alias_field = "exact", "exact_scientific_name", "ScientificName"
                evidence = "GAEZ crop name exactly matches the EcoCrop scientific name after case/punctuation normalization."
            else:
                status, method = "verified_alias", "unique_exact_full_name_in_ecocrop_common_name_or_synonym"
                matching_common = normalized in alias_terms(candidate["COMNAME"])
                matched_alias_field = "COMNAME" if matching_common else "SYNO"
                evidence = f"Exact complete name is present in the unique EcoCrop {matched_alias_field} source field; only punctuation/case normalization was applied."
        else:
            # Similarity is used solely to route records for human review, never to join.
            best = max((SequenceMatcher(None, normalized, alias).ratio() for alias in eco_alias_index), default=0)
            if best >= 0.82:
                status, method = "requires_review", "near_name_only_review_queue_no_mapping"
                evidence = f"No exact alias; nearest normalized alias similarity is {best:.3f}. Similarity is not accepted as identity evidence."

        model_label = model_index.get(normalized, "")
        hort = horticulture_index.get(normalized, [])
        source_row_id = gaez_source_row_id(gaez)
        output.append({
            "gaez_source_row_id": source_row_id,
            "gaez_crop_name": crop_name,
            "canonical_crop_identifier": canonical,
            "canonical_identifier_authority": "EcoCrop EcoPortCode-backed record key" if canonical.startswith("ecocrop:") else "",
            "ecocrop_match_status": status,
            "ecocrop_match_method": method,
            "ecocrop_matched_field": matched_alias_field,
            "ecocrop_candidate_scientific_names_json": json.dumps(candidate_names, ensure_ascii=False),
            "ecocrop_candidate_records_json": json.dumps(candidates, ensure_ascii=False),
            "matched_ecocrop_common_names": next((item["COMNAME"] for item in candidates if item["ScientificName"] in candidate_names), "") if canonical else "",
            "matched_ecocrop_synonyms": next((item["SYNO"] for item in candidates if item["ScientificName"] in candidate_names), "") if canonical else "",
            "krishi_rf_label_exact": model_label,
            "krishi_rf_label_match_status": "exact_target_label_string_only" if model_label else "unmatched",
            "horticulture_name_exact": "; ".join(item["name"] for item in hort),
            "horticulture_match_status": "exact_source_label_only" if hort else "unmatched",
            "horticulture_source_files_json": json.dumps(sorted({source for item in hort for source in item["sources"]}), ensure_ascii=False),
            "match_evidence_or_note": evidence,
            "manual_review_required": str(status not in {"exact", "verified_alias"}).lower(),
            "mapping_limitations": "String alias matches link only to source identity metadata; they do not transfer suitability, varieties, farm conditions, or agronomic equivalence.",
        })
    return output


def build_context_rows(fields: list[str], rows: list[dict[str, str]], query_modified_time: str) -> list[dict[str, str]]:
    output = []
    for row in rows:
        item = dict(row)
        item.update({
            "gaez_source_row_id": gaez_source_row_id(row),
            "source_organization": "FAO Agro-Ecological Zoning (FAO with IIASA collaboration)",
            "source_dataset": "GAEZ v5 Crop Summary Data, Suitability and Attainable Yield theme",
            "source_version": "GAEZ v5 (from companion readme filename/resource metadata); exact export build not recorded",
            "source_url": FAO_CATALOG_URL,
            "documentation_url": GAEZ_DOC_URL,
            "license": LICENSE,
            "attribution": ATTRIBUTION,
            "retrieval_date": "unknown; filesystem timestamp is not assumed to be retrieval date",
            "raw_file_modified_time_local": query_modified_time,
            "documented_units_json": json.dumps(GAEZ_UNITS, ensure_ascii=False, sort_keys=True),
            "production_weight_note": "GAEZ readme says values are dry weight unless otherwise indicated; for some crops production/yield may refer to oil or sugar.",
            "limitation": LIMITATION,
        })
        output.append(item)
    return output


def build_enriched_catalog(catalog_rows: list[dict[str, str]], crosswalk: list[dict[str, str]]) -> list[dict[str, str]]:
    linked: dict[str, list[dict[str, str]]] = {}
    for row in crosswalk:
        if row["ecocrop_match_status"] in {"exact", "verified_alias"} and row["canonical_crop_identifier"]:
            linked.setdefault(row["canonical_crop_identifier"], []).append(row)
    output = []
    for source in catalog_rows:
        item = dict(source)
        refs = linked.get(source.get("record_key", ""), [])
        item["gaez_context_reference_ids_json"] = json.dumps([ref["gaez_source_row_id"] for ref in refs], ensure_ascii=False)
        item["gaez_context_crop_names_json"] = json.dumps([ref["gaez_crop_name"] for ref in refs], ensure_ascii=False)
        item["gaez_context_link_count"] = str(len(refs))
        item["gaez_context_link_status"] = "verified_alias_or_exact_source_name" if refs else "no_verified_gaez_link"
        item["gaez_context_scope_warning"] = "Linked GAEZ values are country-level context only; they are not EcoCrop requirements or farm suitability." if refs else ""
        output.append(item)
    return output


def write_csv(path: Path, rows: list[dict[str, str]], fields: list[str]) -> None:
    with path.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def main(force: bool = False) -> dict[str, Any]:
    if not all(path.is_file() for path in (GAEZ_CSV, GAEZ_DOC, ECO_CSV, ECO_LOOKUP, MASTER_CATALOG, MANIFEST, AUDIT, REPORT)):
        raise FileNotFoundError("Required GAEZ, EcoCrop, or existing processed catalog/documentation file is missing.")
    output_paths = (
        PROCESSED_DIR / "gaez_india_crop_context.csv",
        PROCESSED_DIR / "crop_source_crosswalk.csv",
        PROCESSED_DIR / "enriched_crop_catalog.csv",
    )
    existing = [str(path) for path in output_paths if path.exists()]
    if existing and not force:
        raise FileExistsError("Refusing to overwrite generated outputs without --force: " + ", ".join(existing))

    fields, gaez_rows = read_csv(GAEZ_CSV)
    audit = audit_gaez(fields, gaez_rows)
    expected_selection = {
        "iso3": ["IND"], "country": ["India"], "LC": ["Cropland"], "EXC": ["Total land"],
        "AEZ": ["Total land"], "climate_data_source": ["AgERA5"], "ssp": ["Historical"],
        "time_period": ["2001-2020"], "water_input": ["Rain fed and high input level of management"],
        "geographic_level": ["Country"],
    }
    actual_selection = audit["metadata_dimension_values"]
    selection_mismatches = {field: {"expected": expected, "actual": actual_selection.get(field, [])} for field, expected in expected_selection.items() if actual_selection.get(field, []) != expected}
    audit["selection_mismatches"] = selection_mismatches
    if selection_mismatches:
        raise ValueError(f"GAEZ file metadata do not match the stated query selection: {selection_mismatches}")

    eco_fields, eco_rows = read_csv(ECO_CSV)
    catalog_fields, catalog_rows = read_csv(MASTER_CATALOG)
    if len(catalog_rows) != 2568 or len(catalog_fields) != 68:
        raise ValueError(f"Existing catalog state changed; expected 2568x68, found {len(catalog_rows)}x{len(catalog_fields)}")
    if "record_key" not in catalog_fields or "EcoPortCode" not in catalog_fields:
        raise ValueError("Existing master catalog lacks expected EcoCrop source identity columns.")
    model_labels = get_model_labels()
    horticulture_labels = get_horticulture_labels()
    crosswalk = build_crosswalk(gaez_rows, catalog_rows, model_labels, horticulture_labels)
    enriched = build_enriched_catalog(catalog_rows, crosswalk)
    modified = datetime.fromtimestamp(GAEZ_CSV.stat().st_mtime).astimezone().isoformat(timespec="seconds")
    context = build_context_rows(fields, gaez_rows, modified)

    gaez_out, crosswalk_out, enriched_out = output_paths
    write_csv(gaez_out, context, [*fields, *[key for key in context[0] if key not in fields]])
    crosswalk_fields = list(crosswalk[0]) if crosswalk else []
    write_csv(crosswalk_out, crosswalk, crosswalk_fields)
    write_csv(enriched_out, enriched, [*catalog_fields, *[key for key in enriched[0] if key not in catalog_fields]])

    crosswalk_counts = dict(Counter(row["ecocrop_match_status"] for row in crosswalk))
    model_label_count = sum(bool(row["krishi_rf_label_exact"]) for row in crosswalk)
    horticulture_match_count = sum(row["horticulture_match_status"] == "exact_source_label_only" for row in crosswalk)
    audit["gaez_export"] = {
        **audit,
        "source_path": str(GAEZ_CSV), "sha256": sha256(GAEZ_CSV), "source_document_path": str(GAEZ_DOC),
        "source_organization": "FAO Agro-Ecological Zoning (FAO with IIASA collaboration)",
        "source_url": FAO_CATALOG_URL, "documentation_url": GAEZ_DOC_URL,
        "license": LICENSE, "attribution": ATTRIBUTION,
        "retrieval_date": "unknown; file modification timestamp is recorded separately and is not treated as retrieval date",
        "file_modified_time_local": modified,
        "query_selection_verified_from_rows": actual_selection,
        "expected_selection_mismatches": selection_mismatches,
        "units_and_definitions": GAEZ_UNITS,
        "production_weight_note": "Readme: dry weight unless otherwise indicated; some crop outputs may refer to oil or sugar.",
        "crosswalk_status_counts": crosswalk_counts,
        "exact_random_forest_target_label_matches": model_label_count,
        "exact_horticulture_source_label_matches": horticulture_match_count,
        "ecocrop_source_record_count": len(eco_rows), "existing_master_catalog_rows": len(catalog_rows),
        "enriched_catalog_rows": len(enriched), "enriched_catalog_is_ecocrop_only": True,
        "source_separation_note": "GAEZ context is kept separate from EcoCrop requirement fields and Random Forest training labels. No production or suitability values were converted to farm-level observations or synthetic model training rows.",
        "known_limitations": [LIMITATION, "No GAEZ national-level output is a measurement of an individual field.", "Historical 2001-2020 context under this one management/water scenario is not a future forecast or season calendar.", "No local retrieval date or export build ID was supplied with the CSV."],
    }

    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    manifest["gaez_india_historical_export"] = {
        "dataset": "GAEZ v5 Crop Summary Data (Suitability and Attainable Yield)",
        "source_organization": "FAO Agro-Ecological Zoning; FAO and IIASA collaboration",
        "source_url": FAO_CATALOG_URL, "documentation_url": GAEZ_DOC_URL,
        "version": "GAEZ v5 based on file companion documentation; exact export build unknown",
        "license": LICENSE,
        "attribution": ATTRIBUTION,
        "retrieval_date": "not established from local files",
        "file_modified_time_local": modified,
        "geographic_scope": "India, country level",
        "period": "2001-2020",
        "query_dimensions": actual_selection,
        "units": GAEZ_UNITS,
        "intended_use": "Historical country-level crop suitability and attainable production/yield context; exploratory screening only.",
        "limitations": [LIMITATION, "Suitability classes remain separate; no composite suitability score is derived.", "Does not describe observed farm yields, farm inputs, plot soil, individual farmer outcomes or future weather."],
        "source_file": str(GAEZ_CSV), "source_sha256": sha256(GAEZ_CSV), "documentation_file": str(GAEZ_DOC),
    }
    manifest.setdefault("not_merged_sources", [])
    message = "GAEZ India historical export is retained in separate GAEZ context and crosswalk outputs; not merged into EcoCrop environmental requirements or Random Forest training data."
    if message not in manifest["not_merged_sources"]:
        manifest["not_merged_sources"].append(message)
    manifest["generated_at_utc"] = datetime.now(timezone.utc).isoformat(timespec="seconds")

    old_report = REPORT.read_text(encoding="utf-8")
    old_report = old_report.replace(
        "The full file inventory, CSV row previews, workbook previews and nested FAOSTAT archive entry lists are recorded in `crop_catalog_audit.json` under `source_inventory`. The available GAEZ CSV is a 178-row sample, with a readme workbook and query scripts; the full Crop Summary Data smart-CSV and GAEZ schema JSON were not found. Its workbook-defined numeric `Y_MS` yield field contains the text `whe` in all 178 rows, so the sample has a major field-quality anomaly. No schema/sample is treated as complete observations.",
        "The full file inventory, CSV row previews, workbook previews and nested FAOSTAT archive entry lists are recorded in `crop_catalog_audit.json` under `source_inventory`. The raw directory contains a separate 178-row GAEZ sample and the 52-row India historical query export audited below. The unfiltered Crop Summary Data smart-CSV and GAEZ schema JSON were not found. The sample's workbook-defined numeric `Y_MS` yield field contains the text `whe` in all 178 rows, a major quality anomaly; the sample is not treated as a complete dataset. The India export is retained as country-level context, not as individual farm observations."
    )
    section = render_gaez_report(audit["gaez_export"], crosswalk_counts, model_label_count, horticulture_match_count)
    if GAEZ_SECTION_MARKER in old_report:
        old_report = old_report.split(GAEZ_SECTION_MARKER, 1)[0].rstrip()
    REPORT.write_text(old_report.rstrip() + "\n\n" + GAEZ_SECTION_MARKER + "\n" + section, encoding="utf-8")
    MANIFEST.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    AUDIT.write_text(json.dumps(audit, ensure_ascii=False, indent=2), encoding="utf-8")
    return {
        "gaez_rows": len(context), "crosswalk_rows": len(crosswalk), "crosswalk_status_counts": crosswalk_counts,
        "rf_exact_label_matches": model_label_count, "horticulture_exact_label_matches": horticulture_match_count,
        "enriched_catalog_rows": len(enriched), "outputs": [str(path) for path in (*output_paths, MANIFEST, AUDIT, REPORT)],
    }


def render_gaez_report(audit: dict[str, Any], statuses: dict[str, int], model_count: int, hort_count: int) -> str:
    lines = [
        "## GAEZ India historical crop context and source crosswalk", "",
        f"- Export rows/crops: **{audit['row_count']}** / **{audit['unique_crop_count']}**; columns: **{audit['column_count']}**.",
        f"- Exact duplicate rows: **{audit['exact_duplicate_extra_rows']}**; duplicate crop labels: **{len(audit['duplicate_crop_names'])}**.",
        f"- Numeric missing cells: **{sum(audit['numeric_missing_by_field'].values())}**; invalid/non-finite cells: **{len(audit['nonnumeric_or_nonfinite_cells'])}**; negative values: **{len(audit['negative_numeric_cells'])}**.",
        f"- Suitability area partitions within the explicit audit tolerance: **{audit['suitability_area_partition']['rows_within_tolerance']}/{audit['suitability_area_partition']['rows_checked']}**.",
        f"- Crosswalk EcoCrop statuses: **{json.dumps(statuses, sort_keys=True)}**.",
        f"- Exact target-label strings in current RF training CSV: **{model_count}**; exact horticulture source-label matches: **{hort_count}**.",
        "- Every GAEZ crop remains in the crosswalk even where no EcoCrop identity was assigned. Near-name comparison only queues manual review and never creates a mapping.",
        "- GAEZ values are kept in a distinct context table with original columns; no class aggregation, synthetic farm-level data, or model training is performed.",
        "- The attached FAO catalog record identifies the GAEZ v5 Crop Summary Data resource and lists CC BY 4.0; exact export retrieval date/build ID is not in the local file metadata. Attribution is recorded in `source_manifest.json`.",
        "- Units from the companion workbook: area indicators in km²; potential-production indicators in 1000 tons; yields in kg.ha-1. README states dry weight unless otherwise indicated and notes some outputs may refer to oil or sugar.",
        "- Suitability class areas are checked against `EXTENTS` with an explicit audit tolerance `max(1 km², 0.01% of EXTENTS)`. This tolerance is an audit choice, not asserted to be a GAEZ-published rounding rule.",
        "- The resulting catalog/crosswalk cannot establish local farm suitability or model coverage; the 22-class Random Forest target labels remain a separate, much smaller set.",
        "",
        "Outputs: `gaez_india_crop_context.csv`, `crop_source_crosswalk.csv`, and `enriched_crop_catalog.csv`.",
    ]
    return "\n".join(lines)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--force", action="store_true", help="Replace only this pipeline's three generated CSVs and update the GAEZ audit sections/metadata.")
    args = parser.parse_args()
    print(json.dumps(main(force=args.force), ensure_ascii=False, indent=2))
