"""Evidence-gated EcoCrop interval screening; it does not calculate a score."""

import math
import re


SCREEN_GROUPS = {
    "temperature": {"minimum": "TMIN", "optimum_minimum": "TOPMN", "optimum_maximum": "TOPMX", "maximum": "TMAX", "unit": "not_documented"},
    "rainfall_annual": {"minimum": "RMIN", "optimum_minimum": "ROPMN", "optimum_maximum": "ROPMX", "maximum": "RMAX", "unit": "not_documented"},
    "soil_ph": {"minimum": "PHMIN", "optimum_minimum": "PHOPMN", "optimum_maximum": "PHOPMX", "maximum": "PHMAX", "unit": "pH_scale"},
}
CATEGORICAL_GROUPS = {
    "soil_texture": {"optimal": "TEXT", "absolute": "TEXTR", "description": "soil texture"},
    "drainage": {"optimal": "DRA", "absolute": "DRAR", "description": "soil drainage"},
}


def _finite(value):
    if isinstance(value, bool):
        return None
    try:
        parsed = float(value)
    except (TypeError, ValueError):
        return None
    return parsed if math.isfinite(parsed) else None


def _category_tokens(value):
    if not isinstance(value, str) or value.strip().casefold() in {"", "na", "n/a", "null"}:
        return set()
    return {re.sub(r"\s+", " ", part.strip().casefold()) for part in value.split(",") if part.strip()}


def screen_crop_profile(profile, measurements, measurement_sources=None, measurements_verified=False):
    """Compare entered conditions only to complete documented EcoCrop ranges.

    `measurements_verified` is an internal trust flag; the public API never sets
    it. User-supplied form values therefore cannot produce a fully compatible
    status. A mismatch remains explicitly a potential mismatch against the
    entered value, not a verified farm diagnosis.
    """
    measurements = measurements if isinstance(measurements, dict) else {}
    measurement_sources = measurement_sources if isinstance(measurement_sources, dict) else {}
    profile_requirements = (profile or {}).get("environmental_requirements", {})
    checked = []
    not_assessed = []
    mismatch = False

    for group, fields in SCREEN_GROUPS.items():
        entry = profile_requirements.get(group, {})
        source_values = entry.get("source_values", {})
        source_status = entry.get("source_status", "missing")
        measurement = measurements.get(group)
        measured = _finite(measurement.get("value")) if isinstance(measurement, dict) else _finite(measurement)

        if source_status != "complete_consistent":
            not_assessed.append({"requirement": group, "reason": f"EcoCrop source profile is {source_status or 'missing'}; no complete ordered range is available."})
            continue
        if entry.get("units_verified") is not True:
            not_assessed.append({"requirement": group, "reason": entry.get("unit_note") or "The source unit is not verified; values were not compared."})
            continue
        if measured is None:
            not_assessed.append({"requirement": group, "reason": "A finite user measurement was not supplied."})
            continue

        keys = fields
        absolute_min = _finite(source_values.get(keys["minimum"]))
        optimum_min = _finite(source_values.get(keys["optimum_minimum"]))
        optimum_max = _finite(source_values.get(keys["optimum_maximum"]))
        absolute_max = _finite(source_values.get(keys["maximum"]))
        if None in (absolute_min, optimum_min, optimum_max, absolute_max) or not absolute_min <= optimum_min <= optimum_max <= absolute_max:
            not_assessed.append({"requirement": group, "reason": "The source interval is incomplete or internally inconsistent."})
            continue

        if measured < absolute_min or measured > absolute_max:
            result = "outside_absolute_range"
            mismatch = True
        elif optimum_min <= measured <= optimum_max:
            result = "within_optimal_range"
        else:
            result = "within_absolute_outside_optimal_range"
        checked.append({
            "requirement": group,
            "entered_value": measured,
            "unit": fields["unit"],
            "source": measurement_sources.get(group, "not_recorded"),
            "source_status": "verified_measurement" if measurements_verified else "user_provided_unverified",
            "comparison": result,
            "absolute_range": [absolute_min, absolute_max],
            "optimal_range": [optimum_min, optimum_max],
        })

    for group, fields in CATEGORICAL_GROUPS.items():
        entry = profile_requirements.get(group, {})
        source_values = entry.get("source_values", {})
        source_optimal = _category_tokens(source_values.get(fields["optimal"], ""))
        source_absolute = _category_tokens(source_values.get(fields["absolute"], ""))
        raw_measurement = measurements.get(group)
        measurement = raw_measurement.get("value") if isinstance(raw_measurement, dict) else raw_measurement
        value = re.sub(r"\s+", " ", measurement.strip().casefold()) if isinstance(measurement, str) and measurement.strip() else ""

        if not source_optimal and not source_absolute:
            not_assessed.append({"requirement": group, "reason": "EcoCrop has no source descriptor for this profile."})
            continue
        if not value:
            not_assessed.append({"requirement": group, "reason": f"No {fields['description']} observation was supplied."})
            continue

        if value in source_optimal:
            comparison = "matches_source_optimal_category"
        elif value in source_absolute:
            comparison = "matches_source_absolute_category; optimal category not matched"
        elif source_absolute:
            comparison = "outside_source_absolute_categories"
            mismatch = True
        else:
            not_assessed.append({"requirement": group, "reason": "The source has no absolute descriptor to assess a mismatch."})
            continue
        checked.append({
            "requirement": group,
            "entered_value": measurement,
            "unit": "source category",
            "source": measurement_sources.get(group, "user_reported_unverified"),
            "source_status": "user_provided_unverified",
            "comparison": comparison,
            "absolute_categories": sorted(source_absolute),
            "optimal_categories": sorted(source_optimal),
        })

    if mismatch:
        status = "potential_mismatch"
    elif len(checked) >= len(SCREEN_GROUPS) and not not_assessed and measurements_verified:
        status = "compatible"
    elif checked:
        status = "conditional"
    else:
        status = "not_assessed"

    return {
        "status": status,
        "checked_requirements": checked,
        "not_assessed_requirements": not_assessed,
        "summary": {
            "potential_mismatch": "At least one entered value falls outside the recorded absolute EcoCrop range; verify the measurement, units and crop profile before acting.",
            "conditional": "Some source ranges were compared, but units, provenance, regional applicability or other requirements remain unverified.",
            "compatible": "All configured ranges matched verified measurements; this remains a screening result, not a guarantee of crop success.",
            "not_assessed": "The available profile and verified inputs do not support a defensible environmental comparison.",
        }[status],
        "measurement_provenance": "Values submitted through this API are user-provided and are not independently verified.",
        "regional_calendar": {"status": "not_assessed", "reason": "No verified region-specific crop calendar is configured; no planting date or window was inferred."},
        "score": None,
        "probability": None,
        "gaez_usage": "Country-level GAEZ historical indicators are context only and are not used as farm-level measurements or a suitability score.",
    }
