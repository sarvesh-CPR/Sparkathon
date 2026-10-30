# Crop recommendation: data limits and interpretation

## Current model and data

The API loads `crop_project1/crop_project/model.pkl`. The checked artifact is a
100-tree `RandomForestClassifier` with 22 classes and these saved feature names,
in order: `N`, `P`, `K`, `temperature`, `humidity`, `ph`, `rainfall`. The training
script fits the raw CSV columns in that order. It does not encode or scale them,
create a validation/test split, set a random seed, or record evaluation results.
Inference validates the artifact feature-name order and forwards one numeric row
in exactly that order. Soil image class and field area are not model features.

The current CSV has 2,200 rows and 8 columns; every one of its 22 crop labels has
100 rows. The audit found no missing cells, invalid/non-finite feature values,
exact duplicate rows, or repeated seven-feature vectors. Observed value ranges
are used only for input bounds. CSV headers do not document units, provenance,
measurement methods, location, variety, planting season, or the source of labels.
Balanced counts and distinct rows do not establish realistic or representative
farm observations. No independent accuracy, top-3 accuracy, per-class metric,
or confusion matrix is available for this artifact.

The crop form therefore marks feature units and input origin as undocumented.
Its result is labelled an experimental Random Forest candidate and shows the
uncalibrated forest vote share, not the probability of crop success. Zero-vote
classes are omitted from the displayed candidate list. Input changes clear the
result; stale asynchronous responses are ignored.

## Contextual assessment

The API separately returns `contextual_assessment.status = not_assessed`. It
does not translate the five visual soil labels into N/P/K, pH, texture, drainage,
or fertility, and does not make a region or season assumption. Country/state,
district or agroclimatic zone, planting date/season, variety, measured soil
properties, water availability, and source-backed crop requirements are not
available as a coherent validated rule set in this repository. No arbitrary
weights or suitability percentages are calculated. Model candidates may be
used to start a conversation, but are not farm-specific recommendations.

The FAO references below support the *methodological need* to match crop
requirements with climate, soil, management and location; they are displayed as
references only. No crop thresholds from these pages are loaded or applied by
KRISHI. ECOCROP is a global reference and FAO states it was discontinued around
2015 and later made accessible through GAEZ; it is not a substitute for locally
validated variety, season and management recommendations.

- FAO, [ECOCROP](https://ecocrop.apps.fao.org/ecocrop/srv/en/home): global crop
  environmental and soil descriptors. No KRISHI rule values have been imported.
- FAO, [Crop Suitability Assessment (SoilFER/GAEZ)](https://www.fao.org/in-action/soilfer/in-action/crop-suitability-assessment/en):
  explains suitability assessment using crop requirements, soil constraints,
  climate and land-cover information.
- FAO, [ECOCROP overview](https://www.fao.org/geospatial/data-and-tools/data-portals/ecocrop/):
  describes the database scope and discontinuation/access through GAEZ.

These are global methodological sources, not India- or district-specific crop
planting rules. Until a region-specific dataset with provenance and applicability
is selected and reviewed, contextual suitability remains explicitly unknown.

## Reproducible checks

From `crop_project1/crop_project/soil_api`, run:

```powershell
.venv\Scripts\python.exe -m unittest discover -s . -p 'test_*.py' -v
.venv\Scripts\python.exe audit_crop_dataset.py
```

The diagnostic script sends the first CSV row for each label and one-feature
perturbations through the Flask test client and emits full responses. These rows
were used to fit the existing model; they are diagnostics only and must never be
presented as holdout evaluation. It reports that independent metrics are absent.

`model.pkl` reports scikit-learn 1.8.0 when loaded in the provided local service
environment, which currently has scikit-learn 1.9.1. The requirements pin 1.8.0
to match the artifact. Recreate/install the service environment from its
requirements before relying on artifact compatibility; the current environment
was not modified as part of this change.
