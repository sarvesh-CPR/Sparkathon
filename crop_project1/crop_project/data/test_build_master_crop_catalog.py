"""Focused deterministic tests for the standard-library EcoCrop transform."""

import importlib.util
import tempfile
import unittest
from pathlib import Path


SCRIPT = Path(__file__).with_name("build_master_crop_catalog.py")
SPEC = importlib.util.spec_from_file_location("build_master_crop_catalog", SCRIPT)
catalog = importlib.util.module_from_spec(SPEC)
assert SPEC.loader is not None
SPEC.loader.exec_module(catalog)


class CatalogTransformTests(unittest.TestCase):
    def test_preserves_source_fields_and_common_name_search(self):
        row = {
            "EcoPortCode": "123",
            "ScientificName": "Testus planta",
            "COMNAME": "Café-Bean",
            "CAT": "Food, Vegetable",
            "TMIN": "2", "TOPMN": "10", "TOPMX": "25", "TMAX": "35",
            "RMIN": "100", "ROPMN": "300", "ROPMX": "900", "RMAX": "1200",
            "PHMIN": "4", "PHOPMN": "5", "PHOPMX": "7", "PHMAX": "8",
            "GMIN": "90", "GMAX": "140",
        }
        result = catalog.transform_record(row)
        self.assertEqual(result["COMNAME"], "Café-Bean")
        self.assertEqual(result["ScientificName"], "Testus planta")
        self.assertEqual(result["CAT"], "Food, Vegetable")
        self.assertEqual(result["common_name_search"], "cafe bean")
        self.assertEqual(result["record_key"], "ecocrop:123")
        self.assertEqual(result["source_category_terms_json"], '["Food", "Vegetable"]')
        self.assertEqual(result["krishi_crop_category"], "unknown")
        self.assertEqual(result["temperature_requirement_status"], "complete_consistent")
        self.assertEqual(result["crop_cycle_requirement_status"], "complete_consistent")

    def test_missing_values_are_not_imputed(self):
        result = catalog.transform_record({"EcoPortCode": "8", "COMNAME": "Crop"})
        self.assertEqual(result["COMNAME"], "Crop")
        self.assertEqual(result["temperature_requirement_status"], "missing")
        self.assertEqual(result["rainfall_annual_requirement_status"], "missing")
        self.assertEqual(result["soil_ph_requirement_status"], "missing")
        self.assertEqual(result["crop_cycle_requirement_status"], "missing")
        self.assertEqual(result["has_any_source_environmental_requirement"], "false")

    def test_partial_and_order_violation_are_distinguished(self):
        partial = catalog.transform_record({"TMIN": "2", "TOPMN": "", "TOPMX": "25", "TMAX": "35"})
        reversed_bounds = catalog.transform_record({"PHMIN": "8", "PHOPMN": "5", "PHOPMX": "7", "PHMAX": "9"})
        self.assertEqual(partial["temperature_requirement_status"], "partial")
        self.assertEqual(reversed_bounds["soil_ph_requirement_status"], "complete_order_violation")

    def test_source_identity_fallback_does_not_claim_authoritative_id(self):
        rows = [
            {"EcoPortCode": "", "ScientificName": "Alpha beta"},
            {"EcoPortCode": "", "ScientificName": "Alpha beta"},
        ]
        result = catalog._build_catalog_rows(rows, "raw/ecocrop/EcoCrop_DB.csv")
        self.assertEqual(result[0]["record_key_basis"], "derived_source_row_hash_fallback_not_authoritative")
        self.assertEqual(result[1]["record_key_basis"], "derived_source_row_hash_fallback_not_authoritative")
        self.assertEqual(result[0]["record_key"], result[1]["record_key"])

    def test_csv_audit_counts_rows_duplicates_and_missing_values(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            source = Path(temp_dir) / "eco.csv"
            lookup = Path(temp_dir) / "lookup.csv"
            source.write_text(
                "EcoPortCode,ScientificName,COMNAME,CAT,TMIN,TOPMN,TOPMX,TMAX\n"
                "1,Alpha beta,Alpha,Food,2,10,20,30\n"
                "2,Alpha beta,,Food,2,10,20,30\n",
                encoding="utf-8",
            )
            lookup.write_text("Variable,Explanation\nTMIN,Minimum temperature\n", encoding="utf-8")
            result = catalog.audit_ecocrop(source, lookup)
        self.assertEqual(result["record_count"], 2)
        self.assertEqual(result["unique_nonmissing_scientific_names"], 1)
        self.assertEqual(result["scientific_name_duplicate_extra_rows"], 1)
        self.assertEqual(result["records_with_common_name"], 1)
        self.assertEqual(result["requirement_group_status_counts"]["temperature"]["complete_consistent"], 2)


if __name__ == "__main__":
    unittest.main()
