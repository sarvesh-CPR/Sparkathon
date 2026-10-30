"""Preprocessing and class-index tests with a stub model; no accuracy is tested."""

import unittest
import json
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import numpy as np
from PIL import Image

from train_model import predict_soil


class StubModel:
    output_shape = (None, 5)
    input_shape = (None, 224, 224, 3)

    def __init__(self, output):
        self.output = output
        self.seen_batch = None

    def predict(self, batch, verbose=0):
        self.seen_batch = batch
        return self.output


class LoadableStubModel:
    output_shape = (None, 5)
    input_shape = (None, 224, 224, 3)

    @staticmethod
    def get_layer(name):
        if name != "mobilenet_input_scaling":
            raise ValueError(name)
        return SimpleNamespace(get_config=lambda: {"scale": 2.0, "offset": -1.0})


class MismatchedLoadableStubModel(LoadableStubModel):
    output_shape = (None, 4)


class PredictSoilTests(unittest.TestCase):
    def test_rgb_resize_normalization_and_class_order(self):
        model = StubModel(np.array([[0.05, 0.7, 0.1, 0.1, 0.05]], dtype=np.float32))
        labels = ["Black Soil", "Cinder Soil", "Laterite Soil", "Peat Soil", "Yellow Soil"]
        image = Image.new("RGB", (8, 4), color=(255, 0, 128))
        with patch.object(predict_soil, "_load_assets", return_value=(model, labels)):
            result = predict_soil.predict_soil_image(image)

        self.assertEqual(result["soil_class"], "Cinder Soil")
        self.assertAlmostEqual(result["model_score"], 0.7, places=5)
        self.assertEqual(model.seen_batch.shape, (1, 224, 224, 3))
        self.assertEqual(model.seen_batch.dtype, np.float32)
        np.testing.assert_allclose(model.seen_batch[0, 0, 0], [1.0, 0.0, 128 / 255], atol=1e-6)

    def test_model_output_shape_is_checked(self):
        model = StubModel(np.array([[0.2, 0.8]], dtype=np.float32))
        labels = ["Black Soil", "Cinder Soil", "Laterite Soil", "Peat Soil", "Yellow Soil"]
        with patch.object(predict_soil, "_load_assets", return_value=(model, labels)):
            with self.assertRaises(RuntimeError):
                predict_soil.predict_soil_image(Image.new("RGB", (2, 2)))

    def test_missing_assets_fail_without_silent_fallback(self):
        with patch.dict("os.environ", {
            "SOIL_MODEL_PATH": "missing-model.keras",
            "SOIL_LABELS_PATH": "missing-labels.json",
        }):
            with patch.object(predict_soil, "_MODEL", None), patch.object(predict_soil, "_LABELS", None):
                with self.assertRaises(predict_soil.ModelUnavailableError):
                    predict_soil._load_assets()

    def test_loads_authoritative_metadata_order_and_matching_mobilenet_model(self):
        labels = ["Black Soil", "Cinder Soil", "Laterite Soil", "Peat Soil", "Yellow Soil"]
        with tempfile.TemporaryDirectory() as temporary:
            model_path = Path(temporary) / "soil_classifier.keras"
            labels_path = Path(temporary) / "class_labels.json"
            model_path.write_bytes(b"test model placeholder")
            labels_path.write_text(json.dumps({
                "classes": labels,
                "architecture": "MobileNetV2",
                "model_version": "krishi-soil-mobilenetv2-v1",
                "image_size": [224, 224],
                "input_preprocessing": predict_soil.EXPECTED_PREPROCESSING,
            }), encoding="utf-8")
            model = LoadableStubModel()
            load_model = Mock(return_value=model)
            fake_tf = SimpleNamespace(keras=SimpleNamespace(models=SimpleNamespace(
                load_model=load_model
            )))
            with patch.dict("os.environ", {
                "SOIL_MODEL_PATH": str(model_path),
                "SOIL_LABELS_PATH": str(labels_path),
            }), patch.dict(sys.modules, {"tensorflow": fake_tf}), \
                    patch.object(predict_soil, "_MODEL", None), patch.object(predict_soil, "_LABELS", None):
                loaded_model, loaded_labels = predict_soil._load_assets()
                cached_model, cached_labels = predict_soil._load_assets()

        self.assertIs(loaded_model, model)
        self.assertEqual(loaded_labels, labels)
        self.assertIs(cached_model, model)
        self.assertEqual(cached_labels, labels)
        load_model.assert_called_once()

    def test_rejects_legacy_label_list_metadata(self):
        with tempfile.TemporaryDirectory() as temporary:
            model_path = Path(temporary) / "old_model.h5"
            labels_path = Path(temporary) / "old_labels.json"
            model_path.write_bytes(b"legacy placeholder")
            labels_path.write_text(json.dumps(["Black Soil"]), encoding="utf-8")
            with patch.dict("os.environ", {
                "SOIL_MODEL_PATH": str(model_path),
                "SOIL_LABELS_PATH": str(labels_path),
            }), patch.object(predict_soil, "_MODEL", None), patch.object(predict_soil, "_LABELS", None):
                with self.assertRaises(predict_soil.ModelUnavailableError):
                    predict_soil._load_assets()

    def test_rejects_output_dimension_mismatching_label_metadata(self):
        labels = ["Black Soil", "Cinder Soil", "Laterite Soil", "Peat Soil", "Yellow Soil"]
        with tempfile.TemporaryDirectory() as temporary:
            model_path = Path(temporary) / "soil_classifier.keras"
            labels_path = Path(temporary) / "class_labels.json"
            model_path.write_bytes(b"test model placeholder")
            labels_path.write_text(json.dumps({
                "classes": labels,
                "architecture": "MobileNetV2",
                "model_version": "krishi-soil-mobilenetv2-v1",
                "image_size": [224, 224],
                "input_preprocessing": predict_soil.EXPECTED_PREPROCESSING,
            }), encoding="utf-8")
            fake_tf = SimpleNamespace(keras=SimpleNamespace(models=SimpleNamespace(
                load_model=lambda path, compile=False: MismatchedLoadableStubModel()
            )))
            with patch.dict("os.environ", {
                "SOIL_MODEL_PATH": str(model_path),
                "SOIL_LABELS_PATH": str(labels_path),
            }), patch.dict(sys.modules, {"tensorflow": fake_tf}), \
                    patch.object(predict_soil, "_MODEL", None), patch.object(predict_soil, "_LABELS", None):
                with self.assertRaises(predict_soil.ModelUnavailableError):
                    predict_soil._load_assets()


if __name__ == "__main__":
    unittest.main()
