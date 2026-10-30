"""Optional real-model smoke test over one held-out image per dataset class.

Run with SOIL_HELDOUT_DATASET pointing at a documented dataset containing
test/<class-name>/<image files>. This exercises the actual Flask route and
predictor; it does not assert comprehensive model accuracy.
"""

from __future__ import annotations

import json
import os
import time
import unittest
from pathlib import Path

from irrigation_scheduler.app import create_app
from train_model.predict_soil import predict_soil


CLASS_NAMES = (
    "Black Soil",
    "Cinder Soil",
    "Laterite Soil",
    "Peat Soil",
    "Yellow Soil",
)
SUPPORTED = {".jpg", ".jpeg", ".png", ".webp"}
DATASET = os.environ.get("SOIL_HELDOUT_DATASET")


@unittest.skipUnless(DATASET, "Set SOIL_HELDOUT_DATASET to run real held-out model inference.")
class RealSoilModelSmokeTests(unittest.TestCase):
    def test_one_held_out_image_per_class_via_predict_endpoint(self):
        test_root = Path(DATASET) / "test"
        self.assertTrue(test_root.is_dir(), f"Missing test split: {test_root}")
        client = create_app(model_approved=True).test_client()
        records = []

        for expected in CLASS_NAMES:
            class_dir = test_root / expected
            images = sorted(
                path for path in class_dir.iterdir()
                if path.is_file() and path.suffix.lower() in SUPPORTED
            )
            self.assertTrue(images, f"No supported held-out image in {class_dir}")
            image_path = images[0]
            started = time.perf_counter()
            with image_path.open("rb") as image_file:
                response = client.post(
                    "/predict",
                    data={"file": (image_file, image_path.name)},
                    content_type="multipart/form-data",
                )
            duration = time.perf_counter() - started
            self.assertEqual(response.status_code, 200, response.get_data(as_text=True))
            payload = response.get_json()
            self.assertEqual(payload.get("status"), "classified")
            prediction = payload.get("prediction", {})
            self.assertIn(prediction.get("soil_class"), CLASS_NAMES)
            self.assertEqual(prediction.get("score_interpretation"), "uncalibrated_softmax_score")
            self.assertIsInstance(prediction.get("model_score"), (int, float))
            direct_class, direct_score = predict_soil(image_path)
            self.assertEqual(direct_class, prediction["soil_class"])
            self.assertAlmostEqual(direct_score, prediction["model_score"], places=6)
            record = {
                "expected": expected,
                "predicted": prediction["soil_class"],
                "model_score": prediction["model_score"],
                "matches": expected == prediction["soil_class"],
                "standalone_matches_api": direct_class == prediction["soil_class"]
                and abs(direct_score - prediction["model_score"]) <= 1e-6,
                "duration_seconds": round(duration, 3),
            }
            records.append(record)
            print(json.dumps(record))

        self.assertEqual(len(records), len(CLASS_NAMES))


if __name__ == "__main__":
    unittest.main()
