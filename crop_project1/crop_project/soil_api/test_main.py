import unittest
from unittest.mock import patch
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from crop_inputs import FEATURES, validate_inputs

try:
    from main import app
except ModuleNotFoundError:
    app = None


@unittest.skipIf(app is None, "Crop API runtime dependencies (Flask/joblib/numpy/sklearn) are not installed")
class CropRecommendationApiTests(unittest.TestCase):
    def setUp(self):
        self.client = app.test_client()
        self.values = {"N": 90, "P": 42, "K": 43, "temperature": 20.8, "humidity": 82, "ph": 6.5, "rainfall": 203, "soilType": "Black Soil", "landSizeAcres": 2}

    def test_feature_order_and_soil_context(self):
        values, soil, area = validate_inputs(self.values)
        self.assertEqual(tuple(FEATURES), ("N", "P", "K", "temperature", "humidity", "ph", "rainfall"))
        self.assertEqual(values, [90, 42, 43, 20.8, 82, 6.5, 203])
        self.assertEqual(soil, "Black Soil")
        self.assertEqual(area, 2)

    def test_missing_potassium_is_rejected(self):
        payload = dict(self.values)
        del payload["K"]
        with self.assertRaises(ValueError) as caught:
            validate_inputs(payload)
        self.assertIn("K", caught.exception.args[0])

    def test_non_finite_and_out_of_range_values_are_rejected(self):
        for value in (float("nan"), float("inf"), 206):
            payload = {**self.values, "K": value}
            with self.assertRaises(ValueError):
                validate_inputs(payload)

    def test_api_returns_real_model_rankings_from_stubbed_classifier_contract(self):
        class FixtureModel:
            feature_names_in_ = FEATURES
            classes_ = ["rice", "maize", "cotton"]
            def predict_proba(self, matrix):
                self.matrix = matrix
                return [[0.7, 0.3, 0.0]]
        fixture = FixtureModel()
        with patch("main.model", fixture):
            response = self.client.post("/predict", json=self.values)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json()["recommendations"][0]["crop"], "rice")
        self.assertEqual(list(fixture.matrix[0]), [90, 42, 43, 20.8, 82, 6.5, 203])
        body = response.get_json()
        self.assertEqual(len(body["recommendations"]), 2)
        self.assertEqual(body["recommendations"][0]["score_interpretation"], "uncalibrated_random_forest_vote_share")
        self.assertNotIn("contextual_screening", body["recommendations"][0])
        self.assertEqual(body["contextual_assessment"]["status"], "not_assessed")
        self.assertFalse(body["contextual_assessment"]["data_quality"]["soil_image_class_is_chemical_measurement"])

    def test_api_returns_up_to_eight_nonzero_model_candidates(self):
        class FixtureModel:
            feature_names_in_ = FEATURES
            classes_ = [f"crop_{index}" for index in range(9)]
            def predict_proba(self, matrix):
                return [[0.2, 0.18, 0.16, 0.14, 0.12, 0.1, 0.08, 0.02, 0.0]]
        with patch("main.model", FixtureModel()), patch("main.model_candidate_profile", return_value={"status": "unmatched", "profiles": []}):
            response = self.client.post("/predict", json=self.values)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.get_json()["recommendations"]), 8)
        self.assertEqual(response.get_json()["recommendations"][0]["crop"], "crop_0")

    def test_invalid_api_input_returns_field_errors(self):
        response = self.client.post("/predict", json={**self.values, "K": ""})
        self.assertEqual(response.status_code, 400)
        self.assertIn("K", response.get_json()["fields"])

    def test_catalog_endpoint_returns_documented_schema(self):
        fixture = {
            "schema_version": "1.0",
            "items": [],
            "pagination": {"page": 1, "page_size": 50, "total": 0, "pages": 0},
            "filters": {"available_source_categories": ["cereals & pseudocereals"]},
            "crosswalk_summary": {"verified_alias": 31, "ambiguous": 8, "requires_review": 9, "unmatched": 4},
            "limitations": ["Catalog entries are not automatically recommendations."],
        }
        with patch("main.catalog_response", return_value=fixture):
            response = self.client.get("/crops/catalog?category=cereals")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json(), fixture)

    def test_catalog_endpoint_reports_unavailable_data_without_fallback(self):
        from catalog_service import CatalogError
        with patch("main.catalog_response", side_effect=CatalogError("missing")):
            response = self.client.get("/crops/catalog")
        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.get_json()["error"], "catalog_unavailable")

    def test_catalog_endpoint_rejects_invalid_filters(self):
        response = self.client.get("/crops/catalog?page=0")
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.get_json()["error"], "invalid_filter")

    def test_contextual_candidates_uses_category_and_keeps_unknown_calendar_explicit(self):
        fixture = {
            "schema_version": "1.0", "items": [{"record_key": "ecocrop:1", "farm_context_assessment": {"status": "not_assessed"}}],
            "pagination": {"page": 1, "page_size": 12, "total": 1, "pages": 1},
            "filters": {"category": "vegetables"}, "candidate_pool": {"type": "catalog_category_membership"},
            "farm_context": {"planting_window": {"status": "not_assessed"}},
        }
        with patch("main.contextual_candidate_response", return_value=fixture) as service:
            response = self.client.post("/crops/contextual-candidates", json={
                "filters": {"category": "vegetables"},
                "farm_context": {"country": "India", "state": "Haryana", "water_availability": "rain_fed"},
                "measurements": {"soil_ph": 6.5}, "measurement_sources": {"soil_ph": "soil_lab"},
            })
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json()["items"][0]["record_key"], "ecocrop:1")
        self.assertEqual(service.call_args.args[0]["category"], "vegetables")

    def test_contextual_candidates_reject_invalid_ph_and_texture(self):
        base = {"filters": {"category": "all"}, "farm_context": {}, "measurements": {}, "measurement_sources": {}}
        response = self.client.post("/crops/contextual-candidates", json={**base, "measurements": {"soil_ph": 14.1}})
        self.assertEqual(response.status_code, 400)
        response = self.client.post("/crops/contextual-candidates", json={**base, "farm_context": {"soil_texture": "clay"}})
        self.assertEqual(response.status_code, 400)

    def test_catalog_screen_preserves_profile_and_has_no_score(self):
        from environmental_screening import screen_crop_profile
        profile = {
            "record_key": "ecocrop:1",
            "common_name": "Maize",
            "environmental_requirements": {},
            "planting_window": {"status": "not_assessed"},
        }
        with patch("main.load_profile", return_value=profile):
            response = self.client.post("/crops/catalog/screen", json={
                "record_key": "ecocrop:1",
                "measurements": {"soil_ph": 6.5},
                "measurement_sources": {"soil_ph": "soil_lab"},
            })
        self.assertEqual(response.status_code, 200)
        body = response.get_json()
        self.assertEqual(body["record_key"], "ecocrop:1")
        self.assertEqual(body["crop"]["common_name"], "Maize")
        self.assertIsNone(body["assessment"]["score"])
        self.assertIsNone(body["assessment"]["probability"])

    def test_catalog_screen_rejects_bad_request_and_missing_record(self):
        response = self.client.post("/crops/catalog/screen", json={"measurements": []})
        self.assertEqual(response.status_code, 400)
        with patch("main.load_profile", return_value=None):
            response = self.client.post("/crops/catalog/screen", json={"record_key": "missing"})
        self.assertEqual(response.status_code, 404)


if __name__ == "__main__":
    unittest.main()
