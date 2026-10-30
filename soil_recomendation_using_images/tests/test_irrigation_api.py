import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
try:
    from irrigation_scheduler.app import create_app
except ModuleNotFoundError:
    create_app = None


@unittest.skipIf(create_app is None, "Irrigation API runtime dependencies are not installed")
class IrrigationApiTests(unittest.TestCase):
    def setUp(self):
        self.client = create_app(predictor=lambda _image: {}, model_approved=False).test_client()

    def test_full_season_contract_returns_complete_maize_schedule(self):
        response = self.client.post("/irrigation/schedule", json={
            "crop": "maize", "planting_date": "2026-01-01", "area_acres": 1,
            "horizon": "full_season", "irrigation_method": "drip",
        })
        self.assertEqual(response.status_code, 200)
        body = response.get_json()
        self.assertEqual(body["duration_days"], 95)
        self.assertEqual(body["schedule"][-1]["day_after_planting"], 95)
        self.assertEqual(body["schedule"][-1]["action_type"], "crop_cycle_boundary")

    def test_unknown_crop_is_a_field_validation_error(self):
        response = self.client.post("/irrigation/schedule", json={
            "crop": "wheat", "planting_date": "2026-01-01", "area_acres": 1,
        })
        self.assertEqual(response.status_code, 400)
        self.assertIn("crop", response.get_json()["fields"])


if __name__ == "__main__":
    unittest.main()
