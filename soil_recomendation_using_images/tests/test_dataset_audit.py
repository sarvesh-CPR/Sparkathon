"""Dataset audit smoke tests use generated temporary images, not training data."""

import tempfile
import unittest
from pathlib import Path

from PIL import Image

from tools.audit_dataset import CLASSES, audit


class DatasetAuditTests(unittest.TestCase):
    def test_counts_and_exact_cross_split_duplicates_are_reported(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            for split_index, split in enumerate(("train", "valid", "test")):
                for class_index, label in enumerate(CLASSES):
                    (root / split / label).mkdir(parents=True)
                    duplicate_pair = class_index == 0 and split_index < 2
                    color = (10, 20, 30) if duplicate_pair else (class_index * 20, split_index * 30, 5)
                    Image.new("RGB", (20, 20), color=color).save(root / split / label / "sample.jpg")

            report = audit(root, classes=CLASSES)
            self.assertEqual(report["total_images"], 15)
            self.assertEqual(len(report["exact_duplicates_cross_split"]), 1)
            self.assertEqual(report["unreadable"], [])

    def test_unreadable_image_is_reported(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            for split in ("train", "valid", "test"):
                for label in CLASSES:
                    folder = root / split / label
                    folder.mkdir(parents=True)
                    (folder / "bad.jpg").write_bytes(b"corrupt")

            report = audit(root, classes=CLASSES)
            self.assertEqual(report["decoded_images"], 0)
            self.assertEqual(len(report["unreadable"]), 15)


if __name__ == "__main__":
    unittest.main()
