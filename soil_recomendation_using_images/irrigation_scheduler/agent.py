from PIL import Image
from train_model.predict_soil import predict_soil_image


def crop_irrigation_agent(image_path):
    with Image.open(image_path) as image:
        prediction = predict_soil_image(image)
    return {
        "Status": "Experimental Classification",
        "Predicted Soil Type": prediction["soil_class"],
        "Model Score": prediction["model_score"],
        "Score Interpretation": "Uncalibrated model score; not a correctness probability.",
        "Limitations": [
            "This is image classification only, not a laboratory soil test.",
            "No pH, nutrient, crop, or irrigation measurements are derived here.",
            "The model must be independently evaluated before agricultural use.",
        ],
    }

