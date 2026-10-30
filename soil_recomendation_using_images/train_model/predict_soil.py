"""Soil image inference. The score is the model's raw softmax output, not a probability."""

from __future__ import annotations

import json
import os
import logging
import time
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image


BASE_DIR = Path(__file__).resolve().parent
DEFAULT_ARTIFACT_DIR = (
    BASE_DIR.parent
    / "model_artifacts"
    / "KRISHI_Soil_MobileNetV2_bundle"
)
DEFAULT_MODEL_PATH = DEFAULT_ARTIFACT_DIR / "soil_classifier.keras"
DEFAULT_LABELS_PATH = DEFAULT_ARTIFACT_DIR / "class_labels.json"
EXPECTED_ARCHITECTURE = "MobileNetV2"
EXPECTED_PREPROCESSING = (
    "RGB bilinear resize, float32 / 255; model includes MobileNetV2 scaling to [-1, 1]"
)


class ModelUnavailableError(RuntimeError):
    """Raised when model assets cannot be loaded or do not match."""


_MODEL: Any = None
_LABELS: list[str] | None = None
logger = logging.getLogger(__name__)


def _load_assets() -> tuple[Any, list[str]]:
    global _MODEL, _LABELS
    if _MODEL is not None and _LABELS is not None:
        return _MODEL, _LABELS

    model_path = Path(os.environ.get("SOIL_MODEL_PATH", DEFAULT_MODEL_PATH)).resolve()
    labels_path = Path(os.environ.get("SOIL_LABELS_PATH", DEFAULT_LABELS_PATH)).resolve()
    if not model_path.is_file() or not labels_path.is_file():
        raise ModelUnavailableError("Soil model assets are not installed.")

    load_started = time.perf_counter()
    try:
        metadata = json.loads(labels_path.read_text(encoding="utf-8"))
        if not isinstance(metadata, dict):
            raise ValueError("Model metadata must be an object created for the selected MobileNetV2 artifact.")
        labels = metadata.get("classes")
        configured_size = metadata.get("image_size")
        if metadata.get("architecture") != EXPECTED_ARCHITECTURE:
            raise ValueError("Model architecture metadata is not MobileNetV2.")
        if metadata.get("input_preprocessing") != EXPECTED_PREPROCESSING:
            raise ValueError("Model preprocessing metadata does not match the inference pipeline.")
        if not isinstance(metadata.get("model_version"), str) or not metadata["model_version"].strip():
            raise ValueError("Model version metadata is required.")
        if not isinstance(configured_size, list) or len(configured_size) != 2 or not all(
            isinstance(size, int) and size > 0 for size in configured_size
        ):
            raise ValueError("image_size metadata must contain two positive integers.")
        if not isinstance(labels, list) or not labels or not all(
            isinstance(label, str) and label.strip() for label in labels
        ):
            raise ValueError("Class labels must be a non-empty list of strings.")
        if len(set(labels)) != len(labels):
            raise ValueError("Class labels must be unique and preserve the model output order.")

        import tensorflow as tf

        model = tf.keras.models.load_model(model_path, compile=False)
        output_shape = model.output_shape
        if not output_shape or output_shape[-1] != len(labels):
            raise ValueError("Model output dimension does not match class labels.")
        input_shape = model.input_shape
        if not input_shape or len(input_shape) != 4 or input_shape[-1] != 3:
            raise ValueError("Model input must be a fixed-size RGB image tensor.")
        model_size = input_shape[1:3]
        if not all(isinstance(size, int) and size > 0 for size in model_size):
            raise ValueError("Model input dimensions must be fixed positive integers.")
        if configured_size and tuple(configured_size) != tuple(model_size):
            raise ValueError("Image size metadata does not match the model input.")
        scaling = model.get_layer("mobilenet_input_scaling")
        scaling_config = scaling.get_config()
        if scaling_config.get("scale") != 2.0 or scaling_config.get("offset") != -1.0:
            raise ValueError("Model does not contain the expected MobileNetV2 [-1, 1] scaling layer.")
    except Exception as exc:
        raise ModelUnavailableError("Soil model assets could not be loaded.") from exc

    _MODEL, _LABELS = model, labels
    logger.info("Soil model loaded and cached in %.3f seconds", time.perf_counter() - load_started)
    return _MODEL, _LABELS


def predict_soil_image(image: Image.Image | bytes) -> dict[str, Any]:
    """Classify a decoded image and return its class and uncalibrated model score."""
    model, labels = _load_assets()
    try:
        inference_started = time.perf_counter()
        model_height, model_width = model.input_shape[1:3]
        import tensorflow as tf

        if isinstance(image, (bytes, bytearray, memoryview)):
            pixels = tf.io.decode_image(bytes(image), channels=3, expand_animations=False)
        else:
            pixels = tf.convert_to_tensor(np.asarray(image.convert("RGB"), dtype=np.uint8))
        # Match image_dataset_from_directory: TensorFlow bilinear resize, then
        # float32 scaling to [0, 1]. The model's embedded layer maps to [-1, 1].
        resized = tf.image.resize(pixels, (model_height, model_width), method="bilinear")
        batch = np.asarray(resized, dtype=np.float32)[None, ...] / 255.0
        output = np.asarray(model.predict(batch, verbose=0))
        if output.ndim != 2 or output.shape != (1, len(labels)):
            raise ValueError("Model returned an unexpected output shape.")
        scores = output[0]
        if not np.isfinite(scores).all():
            raise ValueError("Model returned non-finite scores.")
        if np.any(scores < 0) or np.any(scores > 1) or not np.isclose(scores.sum(), 1.0, atol=1e-3):
            raise ValueError("Model output is not a probability-like softmax vector.")
        index = int(np.argmax(scores))
        logger.info("Soil model inference completed in %.3f seconds", time.perf_counter() - inference_started)
        return {"soil_class": labels[index], "model_score": float(scores[index])}
    except Exception as exc:
        raise RuntimeError("Soil inference failed.") from exc


def predict_soil(image_path: str | Path) -> tuple[str, float]:
    """Backward-compatible path interface for the existing soil agent."""
    result = predict_soil_image(Path(image_path).read_bytes())
    return result["soil_class"], result["model_score"]
