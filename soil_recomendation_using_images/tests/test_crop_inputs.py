import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "crop_project1" / "crop_project" / "soil_api"))
from crop_inputs import FEATURES, validate_inputs


class CropInputTests(unittest.TestCase):
    def setUp(self):
        self.values = {"N": 90, "P": 42, "K": 43, "temperature": 20.8, "humidity": 82, "ph": 6.5, "rainfall": 203, "soilType": "Black Soil", "landSizeAcres": 2}

    def test_model_feature_order_and_context(self):
        values, soil, area = validate_inputs(self.values)
        self.assertEqual(FEATURES, ("N", "P", "K", "temperature", "humidity", "ph", "rainfall"))
        self.assertEqual(values, [90, 42, 43, 20.8, 82, 6.5, 203])
        self.assertEqual((soil, area), ("Black Soil", 2))

    def test_missing_potassium_is_required(self):
        values = dict(self.values)
        values.pop("K")
        with self.assertRaises(ValueError) as error:
            validate_inputs(values)
        self.assertIn("K", error.exception.args[0])

    def test_nan_infinity_and_out_of_training_domain_are_rejected(self):
        for invalid in (float("nan"), float("inf"), 206):
            with self.assertRaises(ValueError):
                validate_inputs({**self.values, "K": invalid})
        with self.assertRaises(ValueError):
            validate_inputs({**self.values, "rainfall": 500})

    def test_invalid_image_label_and_area_are_rejected(self):
        with self.assertRaises(ValueError):
            validate_inputs({**self.values, "soilType": "Loamy"})
        with self.assertRaises(ValueError):
            validate_inputs({**self.values, "landSizeAcres": 0})


if __name__ == "__main__":
    unittest.main()
