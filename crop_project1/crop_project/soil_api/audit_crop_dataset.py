"""Read-only audit of the repository crop CSV and real-model API behavior."""

from __future__ import annotations

import csv
import json
import math
from collections import Counter
from pathlib import Path

from crop_inputs import FEATURES
from main import app, model


CSV_PATH = Path(__file__).resolve().parents[1] / "crop_recommendation" / "Crop_recommendation.csv"


def audit_rows(path=CSV_PATH):
    with Path(path).open(newline="", encoding="utf-8-sig") as stream:
        reader = csv.DictReader(stream)
        fields = reader.fieldnames or []
        rows = list(reader)
    numeric = [name for name in fields if name != "label"]
    labels = Counter(row.get("label", "") for row in rows)
    invalid = []
    ranges = {name: [math.inf, -math.inf] for name in numeric}
    full_rows = Counter()
    feature_rows = Counter()
    for row_number, row in enumerate(rows, start=2):
        for name in numeric:
            try:
                value = float(row.get(name, ""))
            except (TypeError, ValueError):
                invalid.append({"row": row_number, "feature": name, "value": row.get(name)})
                continue
            if not math.isfinite(value):
                invalid.append({"row": row_number, "feature": name, "value": row.get(name)})
                continue
            ranges[name][0] = min(ranges[name][0], value)
            ranges[name][1] = max(ranges[name][1], value)
        full_rows[tuple(row.get(name, "") for name in fields)] += 1
        feature_rows[tuple(row.get(name, "") for name in numeric)] += 1
    return {
        "path": str(path),
        "rows": len(rows),
        "columns": fields,
        "feature_order": numeric,
        "label_distribution": dict(sorted(labels.items())),
        "missing_cells": sum(not row.get(name) for row in rows for name in fields),
        "invalid_or_nonfinite_values": invalid,
        "feature_ranges": ranges,
        "exact_duplicate_extra_rows": sum(count - 1 for count in full_rows.values() if count > 1),
        "duplicate_feature_vector_extra_rows": sum(count - 1 for count in feature_rows.values() if count > 1),
        "independent_split_in_training_script": False,
        "source_and_measurement_protocol_documented": False,
    }


def diagnose_real_api(path=CSV_PATH):
    audit = audit_rows(path)
    with Path(path).open(newline="", encoding="utf-8-sig") as stream:
        rows = list(csv.DictReader(stream))
    representatives = {}
    for row in rows:
        representatives.setdefault(row["label"], row)

    client = app.test_client()
    responses = []
    for expected, row in sorted(representatives.items()):
        payload = {name: float(row[name]) for name in FEATURES}
        response = client.post("/predict", json=payload)
        result = response.get_json()
        responses.append({"expected_training_label": expected, "http_status": response.status_code, "response": result})

    rice = representatives.get("rice")
    perturbations = []
    if rice:
        base = {name: float(rice[name]) for name in FEATURES}
        limits = audit["feature_ranges"]
        changes = {"N": 5, "P": 5, "K": 5, "temperature": 2, "humidity": 5, "ph": 0.2, "rainfall": 20}
        for feature, delta in changes.items():
            perturbed = dict(base)
            low, high = limits[feature]
            perturbed[feature] = min(high, max(low, perturbed[feature] + delta))
            response = client.post("/predict", json=perturbed)
            perturbations.append({
                "changed_feature": feature,
                "submitted_value": perturbed[feature],
                "http_status": response.status_code,
                "response": response.get_json(),
            })

    return {
        "dataset_audit": audit,
        "artifact": {
            "path": str(Path(__file__).resolve().parents[1] / "model.pkl"),
            "feature_names_in_order": list(getattr(model, "feature_names_in_", [])),
            "classes": [str(label) for label in model.classes_],
            "estimators": len(getattr(model, "estimators_", [])),
            "training_version": "1.8.0 (reported by sklearn InconsistentVersionWarning)",
            "independent_performance_metrics": None,
        },
        "representative_training_row_diagnostics_not_holdout_evaluation": responses,
        "one_feature_perturbation_diagnostics_not_holdout_evaluation": perturbations,
        "warning": "Rows are from the CSV used by the model's training script; these diagnostics do not estimate independent accuracy.",
    }


if __name__ == "__main__":
    print(json.dumps(diagnose_real_api(), indent=2, allow_nan=False))
