"""Dependency-free validation and feature ordering for the crop classifier."""
import math

FEATURES = ("N", "P", "K", "temperature", "humidity", "ph", "rainfall")
BOUNDS = {
    "N": (0.0, 140.0), "P": (5.0, 145.0), "K": (5.0, 205.0),
    "temperature": (8.825674745, 43.67549305),
    "humidity": (14.25803981, 99.98187601), "ph": (3.504752314, 9.93509073),
    "rainfall": (20.21126747, 298.5601175),
}
SOILS = {"Black Soil", "Cinder Soil", "Laterite Soil", "Peat Soil", "Yellow Soil"}
PH_SOURCES = {"not_recorded", "soil_lab", "field_meter", "external_measurement", "estimated"}
SOIL_TEXTURE_TYPES = {"heavy", "medium", "light", "wide", "organic"}
DRAINAGE_TYPES = {
    "poorly (saturated >50% of year)",
    "well (dry spells)",
    "excessive (dry/moderately dry)",
}
WATER_AVAILABILITY_TYPES = {"unknown", "rain_fed", "assured_irrigation", "drip", "sprinkler", "other"}


def validate_inputs(data):
    if not isinstance(data, dict):
        raise ValueError({"form": "Provide all seven required measurements as JSON."})
    values, errors = [], {}
    for name in FEATURES:
        if isinstance(data.get(name), bool):
            errors[name] = "Required numeric measurement; booleans are not accepted."
            continue
        try:
            value = float(data.get(name))
        except (TypeError, ValueError):
            errors[name] = "Required numeric measurement."
            continue
        low, high = BOUNDS[name]
        if not math.isfinite(value):
            errors[name] = "Enter a finite number."
        elif not low <= value <= high:
            errors[name] = f"Enter a value within the training-data range {low:g} to {high:g}."
        else:
            values.append(value)
    if errors:
        raise ValueError(errors)
    soil = data.get("soilType") or None
    if soil and (not isinstance(soil, str) or soil not in SOILS):
        raise ValueError({"soilType": "Select a supported soil image class or leave blank."})
    ph_source = data.get("phSource", "not_recorded")
    if not isinstance(ph_source, str) or ph_source not in PH_SOURCES:
        raise ValueError({"phSource": "Select a supported pH value-source label."})
    area = data.get("landSizeAcres")
    if area not in (None, ""):
        try:
            area = float(area)
        except (TypeError, ValueError):
            raise ValueError({"landSizeAcres": "Enter field area in acres."})
        if not math.isfinite(area) or not 0 < area <= 100000:
            raise ValueError({"landSizeAcres": "Area must be greater than zero and at most 100,000 acres."})
    return values, soil, area
