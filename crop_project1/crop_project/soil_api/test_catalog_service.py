import csv
import json
import tempfile
import unittest
from pathlib import Path

from catalog_service import CatalogError, catalog_response, contextual_candidate_response, model_candidate_profile
from environmental_screening import screen_crop_profile


def base_row(key="ecocrop:1", common="maize, corn", scientific="Zea mays", categories=None):
    row = {
        "record_key": key, "record_key_basis": "EcoPortCode", "EcoPortCode": key.split(":")[-1],
        "ScientificName": scientific, "COMNAME": common, "SYNO": "", "CAT": "cereals & pseudocereals",
        "source_category_terms_json": json.dumps(categories if categories is not None else ["cereals & pseudocereals"]),
        "krishi_crop_category": "unknown", "has_any_source_environmental_requirement": "true",
        "source_file": "raw/ecocrop/EcoCrop_DB.csv", "source_attribution": "FAO ECOCROP table",
        "source_license_status": "not verified", "gaez_context_reference_ids_json": "[]",
        "temperature_requirement_status": "complete_consistent", "rainfall_annual_requirement_status": "complete_consistent",
        "soil_ph_requirement_status": "complete_consistent", "crop_cycle_requirement_status": "complete_consistent",
        "TMIN": "5", "TOPMN": "18", "TOPMX": "28", "TMAX": "40",
        "RMIN": "100", "ROPMN": "500", "ROPMX": "1200", "RMAX": "2000",
        "PHMIN": "4", "PHOPMN": "5.5", "PHOPMX": "7", "PHMAX": "9",
        "GMIN": "90", "GMAX": "150",
    }
    return row


def write_csv(path, rows, headers=None):
    headers = headers or list(rows[0]) if rows else (headers or [])
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=headers)
        writer.writeheader()
        writer.writerows(rows)


class CropCatalogServiceTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.catalog = self.root / "catalog.csv"
        self.gaez = self.root / "gaez.csv"
        self.crosswalk = self.root / "crosswalk.csv"
        self.rows = [base_row()]
        write_csv(self.catalog, self.rows)
        write_csv(self.gaez, [], ["gaez_source_row_id", "Crop", "country", "climate_data_source", "ssp", "time_period", "water_input", "geographic_level"])
        write_csv(self.crosswalk, [], ["gaez_source_row_id", "ecocrop_match_status"])

    def tearDown(self):
        self.temp.cleanup()

    def response(self, **filters):
        return catalog_response(filters, self.catalog, self.gaez, self.crosswalk, ["maize", "rice"])

    def test_catalog_schema_pagination_and_source_references(self):
        result = self.response(page_size=1)
        self.assertEqual(result["schema_version"], "1.0")
        self.assertEqual(result["pagination"]["total"], 1)
        item = result["items"][0]
        self.assertEqual(item["record_key"], "ecocrop:1")
        self.assertEqual(item["scientific_name"], "Zea mays")
        self.assertEqual(item["model_coverage"]["label"], "maize")
        self.assertEqual(item["source_category_terms"], ["cereals & pseudocereals"])
        self.assertEqual(item["planting_window"]["status"], "not_assessed")

    def test_category_and_scientific_name_filters_use_source_values(self):
        self.assertEqual(self.response(category="cereals & pseudocereals")["pagination"]["total"], 1)
        self.assertEqual(self.response(scientific_name="zea mays")["pagination"]["total"], 1)
        self.assertEqual(self.response(requirement="soil_ph")["pagination"]["total"], 1)
        self.assertEqual(self.response(requirement="temperature")["pagination"]["total"], 1)
        self.assertEqual(self.response(requirement="crop_cycle")["pagination"]["total"], 1)
        self.assertEqual(self.response(requirement="rainfall_annual")["pagination"]["total"], 1)
        self.assertEqual(self.response(gaez_country="India")["pagination"]["total"], 0)
        with self.assertRaisesRegex(ValueError, "Unsupported EcoCrop source category"):
            self.response(category="fruit")
        self.assertEqual(self.response(requirement="soil_texture")["pagination"]["total"], 0)
        self.assertEqual(self.response(requirement="drainage")["pagination"]["total"], 0)

    def test_krishi_category_filter_uses_only_exact_source_terms_and_keeps_unmapped_empty(self):
        vegetable = base_row("ecocrop:veg", "tomato", "Solanum lycopersicum", ["vegetables"])
        pulse = base_row("ecocrop:pulse", "mung bean", "Vigna radiata", ["pulses (grain legumes)"])
        write_csv(self.catalog, [vegetable, pulse])
        self.assertEqual(self.response(category="vegetables")["items"][0]["record_key"], "ecocrop:veg")
        self.assertEqual(self.response(category="pulses_legumes")["items"][0]["record_key"], "ecocrop:pulse")
        self.assertEqual(self.response(category="oilseeds")["items"], [])
        self.assertEqual(self.response(category="vegetables")["items"][0]["krishi_categories"], ["vegetables"])

    def test_category_candidates_are_independent_of_random_forest_class_list(self):
        vegetable = base_row("ecocrop:tomato", "tomato", "Solanum lycopersicum", ["vegetables"])
        pulse = base_row("ecocrop:mung", "mung bean", "Vigna radiata", ["pulses (grain legumes)"])
        write_csv(self.catalog, [vegetable, pulse])
        result = catalog_response(
            {"category": "vegetables", "page_size": 20}, self.catalog, self.gaez, self.crosswalk,
            ["mungbean", "orange"],
        )
        self.assertEqual([item["record_key"] for item in result["items"]], ["ecocrop:tomato"])
        self.assertFalse(result["items"][0]["model_coverage"]["supported"])

    def test_overlapping_source_terms_can_map_to_multiple_categories(self):
        row = base_row(categories=["vegetables", "fruits & nuts"])
        row["CAT"] = "vegetables, fruits & nuts"
        write_csv(self.catalog, [row])
        profile = self.response(category="vegetables")["items"][0]
        self.assertEqual(set(profile["krishi_categories"]), {"vegetables", "fruits_nuts"})
        self.assertEqual(self.response(category="fruits_nuts")["pagination"]["total"], 1)

    def test_contextual_pool_preserves_source_order_and_marks_regional_calendar_unassessed(self):
        rows = [base_row(categories=["vegetables"]), base_row("ecocrop:veg2", "okra", "Abelmoschus esculentus", ["vegetables"])]
        write_csv(self.catalog, rows)
        result = contextual_candidate_response(
            {"category": "vegetables", "page_size": 1},
            {"country": "India", "state": "Haryana", "water_availability": "rain_fed"},
            {"soil_ph": None}, {}, self.catalog, self.gaez, self.crosswalk, ["maize"],
        )
        self.assertEqual(result["candidate_pool"]["ordering"], "source catalog order; no suitability score or ranking is applied")
        self.assertEqual(result["pagination"]["total"], 2)
        self.assertEqual(len(result["items"]), 1)
        self.assertEqual(result["items"][0]["regional_context"]["assessment_status"], "not_assessed")
        self.assertEqual(result["farm_context"]["planting_window"]["status"], "not_assessed")
        self.assertIsNone(result["items"][0]["farm_context_assessment"].get("score"))

    def test_empty_result_is_empty_and_malformed_data_fails_explicitly(self):
        self.assertEqual(self.response(q="nothing")["items"], [])
        row = self.rows[0].copy()
        row["source_category_terms_json"] = "not-json"
        write_csv(self.catalog, [row])
        with self.assertRaisesRegex(CatalogError, "source categories JSON"):
            self.response()

    def test_ambiguous_exact_alias_is_not_resolved(self):
        second = base_row("ecocrop:2", "maize", "Zea mays var. second")
        write_csv(self.catalog, [self.rows[0], second])
        result = model_candidate_profile("maize", ["maize"], self.catalog, self.gaez, self.crosswalk)
        self.assertEqual(result["status"], "ambiguous")
        self.assertEqual(len(result["profiles"]), 2)

    def test_gaez_link_is_country_context_and_keeps_crosswalk_status(self):
        row = self.rows[0].copy()
        row["gaez_context_reference_ids_json"] = '["g-row-1"]'
        write_csv(self.catalog, [row])
        context = {"gaez_source_row_id": "g-row-1", "Crop": "Maize", "country": "India", "climate_data_source": "AgERA5", "ssp": "Historical", "time_period": "2001-2020", "water_input": "Rain fed", "geographic_level": "Country", "LC": "Cropland", "EXC": "Total land", "AEZ": "Total land", "EXTENTS": "100", "SUIT_VS": "10", "SUIT_S": "20", "SUIT_MS": "30", "SUIT_mS_": "20", "SUIT_vmS_": "10", "SUIT_NS": "10", "PROD_VS": "1", "PROD_S": "2", "PROD_MS": "3", "PROD_mS_": "2", "PROD_vmS_": "1", "Ymax": "5000", "Y_VS": "4000", "Y_S": "3000", "Y_MS": "2000", "Y_mS_": "1000", "Y_vmS_": "500", "attribution": "FAO and IIASA", "source_url": "https://data.fao.org/catalog/dataset/crop-summary-gaez", "license": "CC BY 4.0"}
        write_csv(self.gaez, [context])
        write_csv(self.crosswalk, [{"gaez_source_row_id": "g-row-1", "ecocrop_match_status": "verified_alias"}])
        result = self.response()["items"][0]["gaez_context"][0]
        self.assertEqual(result["geographic_level"], "Country")
        self.assertTrue(result["suitability_context_only"])
        self.assertEqual(result["crop_identity_crosswalk_status"], "verified_alias")
        self.assertEqual(result["suitability_area_km2"]["SUIT_VS"], 10)
        filtered = self.response(gaez_country="India")
        self.assertEqual(filtered["pagination"]["total"], 1)
        self.assertEqual(filtered["filters"]["available_gaez_countries"], ["India"])

    def test_missing_catalog_file_is_not_reported_as_empty_success(self):
        with self.assertRaises(CatalogError):
            catalog_response({}, self.root / "missing.csv", self.gaez, self.crosswalk, ["maize"])


def profile_with_all_ranges():
    return {"environmental_requirements": {
        "temperature": {"source_status": "complete_consistent", "units_verified": True, "source_values": {"TMIN": "5", "TOPMN": "18", "TOPMX": "28", "TMAX": "40"}},
        "rainfall_annual": {"source_status": "complete_consistent", "units_verified": True, "source_values": {"RMIN": "100", "ROPMN": "500", "ROPMX": "1200", "RMAX": "2000"}},
        "soil_ph": {"source_status": "complete_consistent", "units_verified": True, "source_values": {"PHMIN": "4", "PHOPMN": "5.5", "PHOPMX": "7", "PHMAX": "9"}},
        "soil_texture": {"source_status": "complete_consistent", "source_values": {"TEXT": "medium", "TEXTR": "medium, light"}},
        "drainage": {"source_status": "complete_consistent", "source_values": {"DRA": "well (dry spells)", "DRAR": "well (dry spells), poorly (saturated >50% of year)"}},
    }}


class EnvironmentalScreeningTests(unittest.TestCase):
    def test_complete_verified_fixture_can_be_compatible_without_a_score(self):
        result = screen_crop_profile(profile_with_all_ranges(), {"temperature": 22, "rainfall_annual": 800, "soil_ph": 6.2, "soil_texture": "medium", "drainage": "well (dry spells)"}, measurements_verified=True)
        self.assertEqual(result["status"], "compatible")
        self.assertIsNone(result["score"])
        self.assertIsNone(result["probability"])

    def test_missing_temperature_rainfall_and_unverified_units_remain_unassessed(self):
        profile = profile_with_all_ranges()
        profile["environmental_requirements"]["temperature"]["units_verified"] = False
        profile["environmental_requirements"]["rainfall_annual"]["source_status"] = "missing"
        result = screen_crop_profile(profile, {"soil_ph": 6.2}, {"soil_ph": "soil_lab"})
        self.assertEqual(result["status"], "conditional")
        unresolved = {entry["requirement"] for entry in result["not_assessed_requirements"]}
        self.assertIn("temperature", unresolved)
        self.assertIn("rainfall_annual", unresolved)
        self.assertEqual(result["checked_requirements"][0]["source_status"], "user_provided_unverified")

    def test_potential_ph_mismatch_and_unknown_measurement_are_distinguished(self):
        profile = profile_with_all_ranges()
        mismatch = screen_crop_profile(profile, {"soil_ph": 3.5})
        self.assertEqual(mismatch["status"], "potential_mismatch")
        unknown = screen_crop_profile(profile, {"soil_ph": None})
        self.assertEqual(unknown["status"], "not_assessed")
        self.assertIsNone(unknown["probability"])

    def test_texture_and_drainage_are_compared_only_to_exact_source_categories(self):
        profile = profile_with_all_ranges()
        profile["environmental_requirements"].update({
            "soil_texture": {"source_status": "complete_consistent", "source_values": {"TEXT": "medium, heavy", "TEXTR": "medium, heavy, light"}},
            "drainage": {"source_status": "complete_consistent", "source_values": {"DRA": "well (dry spells)", "DRAR": "well (dry spells), poorly (saturated >50% of year)"}},
        })
        result = screen_crop_profile(profile, {"soil_texture": "medium", "drainage": "poorly (saturated >50% of year)"})
        comparisons = {row["requirement"]: row["comparison"] for row in result["checked_requirements"]}
        self.assertEqual(comparisons["soil_texture"], "matches_source_optimal_category")
        self.assertEqual(comparisons["drainage"], "matches_source_absolute_category; optimal category not matched")
        self.assertIsNone(result["score"])

    def test_real_catalog_units_prevent_temperature_and_rainfall_comparison(self):
        row = base_row()
        profile = {
            "environmental_requirements": {
                group: {
                    "source_status": row[status],
                    "units_verified": group == "soil_ph",
                    "source_values": {key: row.get(key, "") for key in fields},
                    "unit_note": "Units not verified in local EcoCrop lookup.",
                }
                for group, fields, status in (
                    ("temperature", ("TMIN", "TOPMN", "TOPMX", "TMAX"), "temperature_requirement_status"),
                    ("rainfall_annual", ("RMIN", "ROPMN", "ROPMX", "RMAX"), "rainfall_annual_requirement_status"),
                    ("soil_ph", ("PHMIN", "PHOPMN", "PHOPMX", "PHMAX"), "soil_ph_requirement_status"),
                )
            }
        }
        screening = screen_crop_profile(profile, {"temperature": 22, "rainfall_annual": 800, "soil_ph": 6.2}, {"soil_ph": "soil_lab"})
        self.assertEqual(screening["status"], "conditional")
        self.assertEqual({x["requirement"] for x in screening["not_assessed_requirements"]}, {"temperature", "rainfall_annual", "soil_texture", "drainage"})


if __name__ == "__main__":
    unittest.main()
