"""Conservative farm-context assessment for Random Forest crop candidates.

The repository does not contain verified crop requirement tables tied to a
country, region, season, variety, or measurement protocol. Until those data are
added, this module deliberately abstains instead of inventing suitability.
"""


FAO_REFERENCES = [
    {
        "organization": "FAO",
        "title": "ECOCROP crop constraints and characteristics database",
        "url": "https://ecocrop.apps.fao.org/ecocrop/srv/en/home",
        "role": "Reference for future crop-specific requirements; no ECOCROP thresholds are loaded or applied here.",
    },
    {
        "organization": "FAO",
        "title": "Crop Suitability Assessment (SoilFER / GAEZ methodology)",
        "url": "https://www.fao.org/in-action/soilfer/in-action/crop-suitability-assessment/en",
        "role": "Methodological reference; it emphasizes crop requirements, soil constraints, climate and topography.",
    },
]


def assess_crop_context(soil_visual_class=None, field_area_acres=None):
    """Return an explicit abstention; never convert image labels into chemistry."""
    return {
        "status": "not_assessed",
        "summary": (
            "The Random Forest provides experimental numeric-feature candidates only. "
            "Farm-specific crop suitability has not been assessed because verified, "
            "region- and season-specific crop requirements are not configured."
        ),
        "provided_context": {
            "soil_visual_class": soil_visual_class,
            "field_area_acres": field_area_acres,
        },
        "not_assessed": [
            "country, state, district or agroclimatic zone",
            "planting season, date and crop variety",
            "soil texture, drainage, salinity and verified laboratory measurements",
            "water availability and locally applicable crop requirements",
        ],
        "data_quality": {
            "crop_training_data_provenance": "not_established_in_repository",
            "training_feature_units_and_measurement_protocol": "not_documented_in_csv",
            "user_measurement_source": "not_recorded_by_form",
            "soil_image_class_is_chemical_measurement": False,
        },
        "references": FAO_REFERENCES,
    }
