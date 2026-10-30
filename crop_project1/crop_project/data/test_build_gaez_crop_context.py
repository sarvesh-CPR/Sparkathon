"""Tests for GAEZ validation and conservative source crosswalk behavior."""

import importlib.util
import unittest
from pathlib import Path


SCRIPT = Path(__file__).with_name("build_gaez_crop_context.py")
SPEC = importlib.util.spec_from_file_location("build_gaez_crop_context", SCRIPT)
pipeline = importlib.util.module_from_spec(SPEC)
assert SPEC.loader is not None
SPEC.loader.exec_module(pipeline)


def gaez_row(crop="Maize", area_delta=0.0):
    row = {
        "iso3": "IND", "country": "India", "LC": "Cropland", "EXC": "Total land", "AEZ": "Total land",
        "Crop": crop, "climate_data_source": "AgERA5", "ssp": "Historical", "time_period": "2001-2020",
        "water_input": "Rain fed and high input level of management", "geographic_level": "Country",
        "EXTENTS": "1000", "SUIT_VS": "100", "SUIT_S": "200", "SUIT_MS": "200", "SUIT_mS_": "200",
        "SUIT_vmS_": "100", "SUIT_NS": "200", "PROD_VS": "10", "PROD_S": "20", "PROD_MS": "30",
        "PROD_mS_": "4", "PROD_vmS_": "1", "Ymax": "5000", "Y_VS": "4000", "Y_S": "3000",
        "Y_MS": "2000", "Y_mS_": "1000", "Y_vmS_": "500",
    }
    row["SUIT_NS"] = str(200 + area_delta)
    return row


class GaezValidationTests(unittest.TestCase):
    def test_source_row_key_includes_query_dimensions(self):
        first = gaez_row("Maize")
        second = dict(first, AEZ="AEZ 7")
        self.assertNotEqual(pipeline.gaez_source_row_id(first), pipeline.gaez_source_row_id(second))
        self.assertEqual(pipeline.gaez_source_row_id(first), pipeline.gaez_source_row_id(dict(first)))

    def test_numeric_parser_rejects_nonfinite_and_accepts_scientific_notation(self):
        self.assertEqual(pipeline.number("1.25e2"), 125.0)
        self.assertIsNone(pipeline.number("wheat"))
        self.assertIsNone(pipeline.number("NaN"))
        self.assertIsNone(pipeline.number("inf"))

    def test_required_column_validation(self):
        with self.assertRaisesRegex(ValueError, "missing required documented columns"):
            pipeline.audit_gaez(["Crop"], [{"Crop": "Wheat"}])

    def test_query_metadata_and_numeric_fields_are_audited(self):
        row = gaez_row()
        fields = list(row)
        result = pipeline.audit_gaez(fields, [row])
        self.assertEqual(result["row_count"], 1)
        self.assertEqual(result["unique_crop_count"], 1)
        self.assertEqual(result["numeric_missing_by_field"]["Y_MS"], 0)
        self.assertEqual(result["suitability_area_partition"]["rows_within_tolerance"], 1)

    def test_duplicate_crop_names_and_inconsistent_area_are_reported(self):
        first = gaez_row("Maize")
        second = gaez_row("Maize", area_delta=2)
        result = pipeline.audit_gaez(list(first), [first, second, first])
        self.assertEqual(result["duplicate_crop_names"], {"Maize": 3})
        self.assertEqual(result["exact_duplicate_extra_rows"], 1)
        self.assertEqual(len(result["suitability_area_partition"]["rows_outside_tolerance"]), 1)

    def test_invalid_numeric_and_missingness_are_not_imputed(self):
        row = gaez_row()
        row["Y_MS"] = "bad"
        row["PROD_VS"] = ""
        result = pipeline.audit_gaez(list(row), [row])
        self.assertEqual(result["numeric_missing_by_field"]["PROD_VS"], 1)
        self.assertEqual(result["nonnumeric_or_nonfinite_cells"], [{"csv_row": 2, "field": "Y_MS", "value": "bad"}])


class CrosswalkTests(unittest.TestCase):
    def test_unique_exact_source_alias_maps_with_traceable_identity(self):
        eco = [{"record_key": "ecocrop:42", "record_key_basis": "EcoPortCode", "EcoPortCode": "42",
                "ScientificName": "Zea mays", "COMNAME": "maize, corn", "SYNO": "Zea mays L."}]
        result = pipeline.build_crosswalk([gaez_row("Maize")], eco, ["maize"], [{"name": "Maize", "sources": ["hort.csv"]}])[0]
        self.assertEqual(result["ecocrop_match_status"], "verified_alias")
        self.assertEqual(result["canonical_crop_identifier"], "ecocrop:42")
        self.assertEqual(result["krishi_rf_label_exact"], "maize")
        self.assertEqual(result["horticulture_match_status"], "exact_source_label_only")
        self.assertEqual(result["manual_review_required"], "false")

    def test_ambiguous_alias_does_not_select_an_identity(self):
        eco = [
            {"record_key": "ecocrop:1", "EcoPortCode": "1", "ScientificName": "Species one", "COMNAME": "bean", "SYNO": ""},
            {"record_key": "ecocrop:2", "EcoPortCode": "2", "ScientificName": "Species two", "COMNAME": "bean", "SYNO": ""},
        ]
        result = pipeline.build_crosswalk([gaez_row("Bean")], eco, [], [])[0]
        self.assertEqual(result["ecocrop_match_status"], "ambiguous")
        self.assertEqual(result["canonical_crop_identifier"], "")
        self.assertEqual(result["ecocrop_candidate_scientific_names_json"], '["Species one", "Species two"]')

    def test_unmatched_and_crop_variants_are_preserved_without_fuzzy_join(self):
        eco = [{"record_key": "ecocrop:1", "EcoPortCode": "1", "ScientificName": "Oryza sativa", "COMNAME": "rice", "SYNO": ""}]
        results = pipeline.build_crosswalk([gaez_row("Wetland rice"), gaez_row("Unlisted crop")], eco, [], [])
        self.assertEqual(results[0]["ecocrop_match_status"], "requires_review")
        self.assertEqual(results[0]["canonical_crop_identifier"], "")
        self.assertEqual(results[1]["ecocrop_match_status"], "unmatched")
        self.assertEqual(results[1]["gaez_crop_name"], "Unlisted crop")

    def test_citrus_is_not_fuzzily_joined_to_orange(self):
        eco = [{"record_key": "ecocrop:1", "EcoPortCode": "1", "ScientificName": "Citrus sinensis", "COMNAME": "orange", "SYNO": ""}]
        result = pipeline.build_crosswalk([gaez_row("Citrus")], eco, ["orange"], [])[0]
        self.assertNotEqual(result["ecocrop_match_status"], "verified_alias")
        self.assertEqual(result["krishi_rf_label_exact"], "")

    def test_enriched_catalog_keeps_unavailable_requirements_empty(self):
        catalog = [{"record_key": "ecocrop:42", "TMIN": "", "ScientificName": "Zea mays"}]
        crosswalk = [{"ecocrop_match_status": "verified_alias", "canonical_crop_identifier": "ecocrop:42",
                      "gaez_source_row_id": "gaez-india-x", "gaez_crop_name": "Maize"}]
        enriched = pipeline.build_enriched_catalog(catalog, crosswalk)[0]
        self.assertEqual(enriched["TMIN"], "")
        self.assertEqual(enriched["gaez_context_reference_ids_json"], '["gaez-india-x"]')
        self.assertEqual(enriched["gaez_context_link_count"], "1")


if __name__ == "__main__":
    unittest.main()
