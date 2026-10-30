"""Crop recommendation API around the project's existing trained Random Forest."""
from flask import Flask, request, jsonify
from flask_cors import CORS
import joblib
import numpy as np
import os
try:
    from .crop_inputs import FEATURES, validate_inputs, SOILS, SOIL_TEXTURE_TYPES, DRAINAGE_TYPES, WATER_AVAILABILITY_TYPES
    from .context_assessment import assess_crop_context
    from .catalog_service import CatalogError, catalog_response, contextual_candidate_response, load_profile, model_candidate_profile
    from .environmental_screening import screen_crop_profile
except ImportError:
    from crop_inputs import FEATURES, validate_inputs, SOILS, SOIL_TEXTURE_TYPES, DRAINAGE_TYPES, WATER_AVAILABILITY_TYPES
    from context_assessment import assess_crop_context
    from catalog_service import CatalogError, catalog_response, contextual_candidate_response, load_profile, model_candidate_profile
    from environmental_screening import screen_crop_profile

app = Flask(__name__)
CORS(app, origins=os.environ.get("KRISHI_FRONTEND_ORIGIN", "http://localhost:5173"))
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
MODEL_PATH = os.path.join(BASE_DIR, "..", "model.pkl")
model = joblib.load(MODEL_PATH)
@app.get("/")
def home():
    return jsonify({"status": "ok", "service": "crop-recommendation", "features": FEATURES})


@app.get("/crops/catalog")
def get_crop_catalog():
    try:
        result = catalog_response(request.args, model_classes=getattr(model, "classes_", ()))
        return jsonify(result)
    except ValueError as error:
        return jsonify({"error": "invalid_filter", "message": str(error)}), 400
    except CatalogError:
        app.logger.exception("Crop catalog is unavailable or malformed")
        return jsonify({"error": "catalog_unavailable", "message": "Crop catalog data are unavailable or invalid."}), 503


@app.post("/crops/contextual-candidates")
def get_contextual_candidates():
    body = request.get_json(silent=True)
    if not isinstance(body, dict):
        return jsonify({"error": "invalid_input", "message": "Provide catalog filters and farm context as a JSON object."}), 400
    filters = body.get("filters", {})
    farm_context = body.get("farm_context", {})
    measurements = body.get("measurements", {})
    sources = body.get("measurement_sources", {})
    if any(not isinstance(value, dict) for value in (filters, farm_context, measurements, sources)):
        return jsonify({"error": "invalid_input", "message": "filters, farm_context, measurements, and measurement_sources must be JSON objects."}), 400
    for key in ("country", "state", "district"):
        if farm_context.get(key) is not None and (not isinstance(farm_context[key], str) or len(farm_context[key]) > 120):
            return jsonify({"error": "invalid_input", "message": f"{key} must be text no longer than 120 characters."}), 400
    soil_class = farm_context.get("soil_visual_class")
    if soil_class and (not isinstance(soil_class, str) or soil_class not in SOILS):
        return jsonify({"error": "invalid_input", "message": "Choose a supported visual soil class or leave it unset."}), 400
    texture = farm_context.get("soil_texture") or ""
    if texture and (not isinstance(texture, str) or texture not in SOIL_TEXTURE_TYPES):
        return jsonify({"error": "invalid_input", "message": "Choose a supported source soil-texture descriptor or leave it unset."}), 400
    drainage = farm_context.get("drainage") or ""
    if drainage and (not isinstance(drainage, str) or drainage not in DRAINAGE_TYPES):
        return jsonify({"error": "invalid_input", "message": "Choose a supported source drainage descriptor or leave it unset."}), 400
    water = farm_context.get("water_availability") or "unknown"
    if not isinstance(water, str) or water not in WATER_AVAILABILITY_TYPES:
        return jsonify({"error": "invalid_input", "message": "Choose a supported water-availability option."}), 400
    ph = measurements.get("soil_ph")
    if ph not in (None, ""):
        try:
            ph = float(ph)
        except (TypeError, ValueError):
            return jsonify({"error": "invalid_input", "message": "Soil pH must be a finite value from 0 to 14."}), 400
        if not np.isfinite(ph) or not 0 <= ph <= 14:
            return jsonify({"error": "invalid_input", "message": "Soil pH must be a finite value from 0 to 14."}), 400
    checked_measurements = {"soil_ph": ph, "soil_texture": texture, "drainage": drainage}
    measurement_sources = {
        "soil_ph": sources.get("soil_ph", "not_recorded"),
        "soil_texture": "user_reported_unverified",
        "drainage": "user_reported_unverified",
    }
    try:
        result = contextual_candidate_response(
            filters, farm_context, checked_measurements, measurement_sources,
            model_classes=getattr(model, "classes_", ()),
        )
        return jsonify(result)
    except ValueError as error:
        return jsonify({"error": "invalid_filter", "message": str(error)}), 400
    except CatalogError:
        app.logger.exception("Contextual crop candidate catalog is unavailable or malformed")
        return jsonify({"error": "catalog_unavailable", "message": "Crop catalog data are unavailable or invalid."}), 503


@app.post("/crops/catalog/screen")
def screen_catalog_crop():
    body = request.get_json(silent=True)
    if not isinstance(body, dict) or not isinstance(body.get("record_key"), str) or not body["record_key"].strip():
        return jsonify({"error": "invalid_input", "message": "Provide a catalog record_key."}), 400
    try:
        profile = load_profile(body["record_key"], model_classes=getattr(model, "classes_", ()))
        if profile is None:
            return jsonify({"error": "crop_not_found", "message": "That crop catalog record was not found."}), 404
        measurements = body.get("measurements", {})
        sources = body.get("measurement_sources", {})
        if not isinstance(measurements, dict) or not isinstance(sources, dict):
            return jsonify({"error": "invalid_input", "message": "Measurements and measurement_sources must be JSON objects."}), 400
        assessment = screen_crop_profile(profile, measurements, sources)
        return jsonify({"record_key": body["record_key"], "crop": profile, "assessment": assessment})
    except CatalogError:
        app.logger.exception("Crop catalog screening could not load the catalog")
        return jsonify({"error": "catalog_unavailable", "message": "Crop catalog data are unavailable or invalid."}), 503


@app.post("/predict")
def predict():
    payload = request.get_json(silent=True)
    try:
        values, soil, area = validate_inputs(payload)
    except ValueError as error:
        fields = error.args[0] if error.args and isinstance(error.args[0], dict) else {"form": "Check the required measurements."}
        return jsonify({"error": "invalid_input", "message": "One or more required inputs are missing or invalid.", "fields": fields}), 400
    try:
        features = np.asarray([values], dtype=float)
        if hasattr(model, "feature_names_in_") and tuple(model.feature_names_in_) != FEATURES:
            app.logger.error("Crop model feature order mismatch: %s", model.feature_names_in_)
            return jsonify({"error": "model_configuration", "message": "Crop recommendations are temporarily unavailable."}), 503
        probabilities = np.asarray(model.predict_proba(features)[0], dtype=float)
        if probabilities.ndim != 1 or len(probabilities) != len(model.classes_) or not np.isfinite(probabilities).all():
            raise ValueError("Crop model returned invalid class scores.")
        # Zero-vote labels are not useful candidates and should not be rendered
        # as 0% suitability. Scores remain raw, uncalibrated model outputs.
        pairs = [
            pair for pair in sorted(zip(model.classes_, probabilities), key=lambda pair: pair[1], reverse=True)
            if pair[1] > 0
        ][:8]
        context = assess_crop_context(soil, area)
        enriched_recommendations = []
        catalog_unavailable = False
        for crop, score in pairs:
            recommendation = {
                "crop": str(crop),
                "candidate_source": "existing_random_forest",
                "model_score": float(score),
                "score_interpretation": "uncalibrated_random_forest_vote_share",
                "explanation": "Ranked by the existing Random Forest from the seven submitted numeric features; this is not a farm-specific suitability or success estimate.",
                "catalog_match": {"status": "not_assessed", "profiles": []},
            }
            try:
                match = model_candidate_profile(str(crop), getattr(model, "classes_", ()))
                recommendation["catalog_match"] = match
            except CatalogError:
                catalog_unavailable = True
                app.logger.exception("Catalog enrichment unavailable for a model candidate")
                recommendation["catalog_match"] = {"status": "catalog_unavailable", "profiles": []}
            enriched_recommendations.append(recommendation)
        response = {
            "success": True,
            "recommendations": enriched_recommendations,
            "soil_type_context": soil,
            "land_size_acres": area,
            "input_features": dict(zip(FEATURES, values)),
            "contextual_assessment": context,
            "limitations": [
                "The CSV source, feature units, measurement protocol, and independent validation are not established in this repository.",
                "Image soil class and field area are context only; neither is a Random Forest feature.",
                "No region-, season-, variety-, soil-texture-, or irrigation-specific crop rules are applied.",
                "Random Forest scores are uncalibrated vote shares, not probabilities of crop success."
            ]
        }
        if catalog_unavailable:
            response["catalog_limitation"] = "The Random Forest response is available, but catalog profiles could not be loaded; no profile was fabricated."
        return jsonify(response)
    except Exception:
        app.logger.exception("Crop recommendation inference failed")
        return jsonify({"error": "inference_failed", "message": "Crop recommendations are temporarily unavailable."}), 500


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=int(os.environ.get("CROP_API_PORT", "5000")), debug=False)
