import unittest

from context_assessment import assess_crop_context
from audit_crop_dataset import audit_rows


class CropContextAndDatasetAuditTests(unittest.TestCase):
    def test_context_abstains_without_creating_suitability_percent(self):
        result = assess_crop_context("Black Soil", 2.5)
        self.assertEqual(result["status"], "not_assessed")
        self.assertEqual(result["provided_context"]["soil_visual_class"], "Black Soil")
        self.assertFalse(result["data_quality"]["soil_image_class_is_chemical_measurement"])
        self.assertFalse(any("score" in key or "percent" in key for key in result))
        self.assertTrue(result["references"])
        self.assertIn("no ECOCROP thresholds", result["references"][0]["role"])

    def test_repository_csv_quality_and_training_split_limitation(self):
        result = audit_rows()
        self.assertEqual(result["rows"], 2200)
        self.assertEqual(len(result["label_distribution"]), 22)
        self.assertEqual(set(result["label_distribution"].values()), {100})
        self.assertEqual(result["missing_cells"], 0)
        self.assertEqual(result["invalid_or_nonfinite_values"], [])
        self.assertEqual(result["exact_duplicate_extra_rows"], 0)
        self.assertEqual(result["duplicate_feature_vector_extra_rows"], 0)
        self.assertFalse(result["independent_split_in_training_script"])
        self.assertFalse(result["source_and_measurement_protocol_documented"])


if __name__ == "__main__":
    unittest.main()
