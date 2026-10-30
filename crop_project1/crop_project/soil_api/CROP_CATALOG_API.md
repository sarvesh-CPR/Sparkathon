# Crop Catalog API (schema version 1.0)

The API reads `../data/processed/enriched_crop_catalog.csv`, the linked GAEZ context table, and the explicit crop-source crosswalk. It does not synthesize records. EcoCrop source fields are preserved in each response; source categories remain overlapping EcoCrop terms, not a KRISHI taxonomy.

## `GET /crops/catalog`

Query parameters (all optional):

| Parameter | Meaning |
| --- | --- |
| `q` | Case-insensitive substring search across common name, scientific name, and synonyms. |
| `scientific_name` | Case-insensitive substring filter on scientific name. |
| `category` | Exact EcoCrop source `CAT` term; unsupported terms return HTTP 400. |
| `completeness` | `complete_source_fields`, `partial_source_fields`, or `no_source_requirement_fields`. |
| `requirement` | `temperature`, `rainfall_annual`, `soil_ph`, or `crop_cycle`; matches records whose source status is not `missing`. This does not assert that values have verified units or apply locally. |
| `gaez_country` | Exact country filter for a linked GAEZ country-level context record, e.g. `India`. This is aggregate context, not a local suitability filter. |
| `page`, `page_size` | Positive page number and page size 1–100; defaults are 1 and 50. |

Successful response fields:

```json
{
  "schema_version": "1.0",
  "items": [{
    "record_key": "ecocrop:289",
    "common_name": "...",
    "scientific_name": "...",
    "source_category_terms": ["vegetables"],
    "model_coverage": {"supported": false, "method": "no_exact_model_label_match"},
    "environmental_requirements": {},
    "data_completeness": "partial_source_fields",
    "gaez_context": [],
    "planting_window": {"status": "not_assessed"},
    "source": {},
    "limitations": []
  }],
  "pagination": {"page": 1, "page_size": 50, "total": 0, "pages": 0},
  "filters": {},
  "crosswalk_summary": {},
  "limitations": []
}
```

Errors use JSON `{ "error": "...", "message": "..." }`: HTTP 400 for invalid filters, HTTP 503 when the required catalog is missing or malformed. An empty but valid filtered result is HTTP 200 with `items: []` and `pagination.total: 0`.

## `POST /crops/catalog/screen`

Request body:

```json
{
  "record_key": "ecocrop:289",
  "measurements": {"soil_ph": 6.5, "temperature": 22, "rainfall_annual": 800},
  "measurement_sources": {"soil_ph": "soil_lab"}
}
```

Returns `{ "record_key", "crop", "assessment" }`. The assessment includes `status`, `checked_requirements`, `not_assessed_requirements`, `summary`, provenance, limitations, and `score: null`, `probability: null`. The public API treats submitted values as unverified. Temperature and rainfall are not compared because the local EcoCrop lookup does not establish their units. GAEZ is never used as a farm-level measurement. Missing records return HTTP 404; invalid request shapes return HTTP 400; unavailable catalog data return HTTP 503.

## Data and interpretation limits

`data/processed/source_manifest.json` records the available source URL/attribution and also states that the exact local EcoCrop version, retrieval date, and license were not established. The catalog's occurrence of a plant does not prove that it is a cultivated crop or a Random Forest class. The present dataset has no verified region-specific crop calendar, so planting windows are explicitly unassessed. No crop-suitability score or farm-specific probability is produced.
