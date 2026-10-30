"""HTTP API for soil image classification; no soil-chemistry inference is performed."""

from __future__ import annotations

import os
import math
import warnings
import time
from io import BytesIO

from flask import Flask, jsonify, request
from flask_cors import CORS
from PIL import Image, UnidentifiedImageError
from werkzeug.exceptions import RequestEntityTooLarge

from train_model.predict_soil import (
    ModelUnavailableError,
    predict_soil_image,
)
from irrigation_scheduler.crop_schedule import build_schedule


MAX_UPLOAD_SIZE = 5 * 1024 * 1024
MAX_IMAGE_PIXELS = 20_000_000
SUPPORTED_FORMATS = {"JPEG", "PNG", "WEBP"}


def create_app(predictor=predict_soil_image, model_approved=None) -> Flask:
    app = Flask(__name__)
    app.logger.setLevel(os.environ.get("SOIL_LOG_LEVEL", "INFO").upper())
    # Allow multipart boundaries/headers in addition to the bounded image bytes.
    app.config["MAX_CONTENT_LENGTH"] = MAX_UPLOAD_SIZE + 64 * 1024
    origins = [
        item.strip()
        for item in os.environ.get(
            "SOIL_ALLOWED_ORIGINS", "http://localhost:5173"
        ).split(",")
        if item.strip()
    ]
    CORS(app, resources={r"/predict": {"origins": origins}, r"/irrigation/*": {"origins": origins}})
    app.config["SOIL_MODEL_APPROVED"] = (
        os.environ.get("SOIL_MODEL_APPROVED", "false").strip().lower() == "true"
        if model_approved is None
        else model_approved
    )

    @app.errorhandler(RequestEntityTooLarge)
    def too_large(_error):
        return jsonify({"error": "image_too_large", "message": "Maximum upload size is 5 MB."}), 413

    @app.get("/")
    def health():
        # This reports process health only; model assets are loaded on first inference.
        return jsonify({"status": "ok", "service": "soil-classification"})

    @app.post("/predict")
    def predict():
        request_started = time.perf_counter()
        if not app.config["SOIL_MODEL_APPROVED"]:
            return jsonify({"error": "model_not_released", "message": "Soil classification is not enabled until model evaluation is approved."}), 503

        if "file" not in request.files:
            return jsonify({"error": "missing_file", "message": "Upload an image in the 'file' field."}), 400

        upload = request.files["file"]
        if not upload.filename:
            return jsonify({"error": "empty_filename", "message": "Choose an image file."}), 400

        extension = upload.filename.rsplit(".", 1)[-1].lower() if "." in upload.filename else ""
        if extension not in {"jpg", "jpeg", "png", "webp"}:
            return jsonify({"error": "unsupported_format", "message": "Use a JPG, PNG, or WEBP image."}), 415

        payload = upload.stream.read(MAX_UPLOAD_SIZE + 1)
        if len(payload) > MAX_UPLOAD_SIZE:
            return jsonify({"error": "image_too_large", "message": "Maximum upload size is 5 MB."}), 413
        if not payload:
            return jsonify({"error": "invalid_image", "message": "The uploaded file is empty or invalid."}), 400

        try:
            decode_started = time.perf_counter()
            with warnings.catch_warnings():
                warnings.simplefilter("error", Image.DecompressionBombWarning)
                image = Image.open(BytesIO(payload))
                if image.format not in SUPPORTED_FORMATS:
                    return jsonify({"error": "unsupported_format", "message": "Use a JPG, PNG, or WEBP image."}), 415
                if image.width * image.height > MAX_IMAGE_PIXELS:
                    return jsonify({"error": "image_too_large", "message": "Image dimensions exceed the 20 megapixel limit."}), 413
                image.load()
                image = image.copy()
            app.logger.info(
                "Soil image decode completed in %.3f seconds (dimensions: %dx%d)",
                time.perf_counter() - decode_started,
                image.width,
                image.height,
            )
        except (UnidentifiedImageError, OSError, Image.DecompressionBombError, Image.DecompressionBombWarning, ValueError):
            return jsonify({"error": "invalid_image", "message": "The uploaded file is not a supported, decodable image."}), 400

        predictor_started = time.perf_counter()
        try:
            # Keep validation above, but give the real model original bytes so
            # its TensorFlow decoder and resize match the training pipeline.
            result = predictor(payload)
            soil_class = result.get("soil_class") if isinstance(result, dict) else None
            model_score = result.get("model_score") if isinstance(result, dict) else None
            if (
                not isinstance(soil_class, str)
                or not soil_class.strip()
                or isinstance(model_score, bool)
                or not isinstance(model_score, (int, float))
                or not math.isfinite(model_score)
                or not 0 <= model_score <= 1
            ):
                raise ValueError("Predictor returned an invalid response.")
        except ModelUnavailableError:
            return jsonify({"error": "model_unavailable", "message": "Soil classification is temporarily unavailable."}), 503
        except Exception:
            app.logger.exception("Soil inference failed")
            return jsonify({"error": "inference_failed", "message": "Soil classification failed. Please try another image."}), 500

        app.logger.info(
            "Soil prediction request completed in %.3f seconds (prediction: %.3f seconds; decoded image: %dx%d)",
            time.perf_counter() - request_started,
            time.perf_counter() - predictor_started,
            image.width,
            image.height,
        )

        return jsonify({
            "status": "classified",
            "prediction": {
                "soil_class": result["soil_class"],
                "model_score": float(result["model_score"]),
                "score_interpretation": "uncalibrated_softmax_score",
            },
            "limitations": [
                "This is an experimental image classification result, not a laboratory soil test.",
                "The model score is not a calibrated probability of correctness.",
                "The classifier has not been validated for non-soil image rejection.",
            ],
        }), 200

    @app.post("/irrigation/schedule")
    def irrigation_schedule():
        try:
            return jsonify(build_schedule(request.get_json(silent=True))), 200
        except ValueError as error:
            fields = error.args[0] if error.args and isinstance(error.args[0], dict) else {"form": "Check the schedule inputs."}
            return jsonify({"error": "invalid_input", "message": "The irrigation plan could not be generated from these inputs.", "fields": fields}), 400
        except Exception:
            app.logger.exception("Irrigation schedule generation failed")
            return jsonify({"error": "schedule_unavailable", "message": "The irrigation plan is temporarily unavailable."}), 500

    return app


app = create_app()


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=int(os.environ.get("SOIL_PORT", "5001")), debug=False)
