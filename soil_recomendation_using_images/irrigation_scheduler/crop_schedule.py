"""Deterministic, source-labelled crop-stage planning; never invents weather."""
from datetime import date, timedelta
from datetime import datetime, timezone
import math

ACRES_TO_SQM = 4046.8564224

# Region-specific reference data. Durations are selectable ranges, not universal constants.
CROP_DATA = {
    "rice": {
        "display_name": "Rice", "duration_choices": {"short": 105, "medium": 135, "long": 150},
        "source": "TNAU ICT-AAS Paddy: https://agritech.tnau.ac.in/govt_schemes_services/aas/paddy.html",
        "stage_basis": "Tamil Nadu short/medium/long rice phenology; planting system and variety change duration.",
        "stages": {
            "Establishment / tillering": {"end": {"short": 40, "medium": 55, "long": 60}, "guidance": "Maintain establishment moisture; inspect for water stress and avoid unnecessary standing water."},
            "Panicle initiation": {"end": {"short": 50, "medium": 75, "long": 90}, "guidance": "Water-sensitive reproductive transition; inspect field water and avoid moisture stress."},
            "Heading / flowering": {"end": {"short": 75, "medium": 105, "long": 120}, "guidance": "Protect from water stress; drain excess water and inspect field conditions."},
            "Grain filling / maturity": {"end": {"short": 105, "medium": 135, "long": 150}, "guidance": "Check crop maturity and field water; stop irrigation before harvest according to local extension advice."},
        },
        "events": {"short": [40, 50, 75], "medium": [55, 75, 105], "long": [60, 90, 120]},
    },
    "maize": {
        "display_name": "Maize", "duration_days": 95,
        "source": "TNAU Agriculture guide (water management): https://agritech.tnau.ac.in/pdf/AGRICULTURE.pdf",
        "stage_basis": "TNAU guide phases: establishment 1-14, vegetative 15-39, flowering 40-65, maturity 66-95 days; regional hybrid conditions vary.",
        "stages": {
            "Germination / establishment": {"start": 1, "end": 14, "guidance": "Check seed-zone moisture and emergence; avoid waterlogging."},
            "Vegetative": {"start": 15, "end": 39, "guidance": "Inspect root-zone moisture and crop condition; avoid waterlogging."},
            "Flowering / pollination": {"start": 40, "end": 65, "guidance": "TNAU identifies this as a moisture-sensitive period; inspect soil moisture frequently."},
            "Grain development / maturity": {"start": 66, "end": 95, "guidance": "Adjust irrigation to crop and soil moisture; reduce near maturity based on field conditions."},
        },
        "events": [4, 12, 25, 36, 48, 60],
    },
}


def volume_litres(depth_mm, area_acres):
    """Water volume from depth (mm) and area (acres): 1 mm = 1 L/m²."""
    for label, value in (("depth_mm", depth_mm), ("area_acres", area_acres)):
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value < 0:
            raise ValueError(f"{label} must be a finite, non-negative number")
    return depth_mm * area_acres * ACRES_TO_SQM


def gross_depth_mm(net_depth_mm, efficiency):
    """Convert net depth to gross applied depth using an explicit efficiency (0..1]."""
    if isinstance(net_depth_mm, bool) or not isinstance(net_depth_mm, (int, float)) or not math.isfinite(net_depth_mm) or net_depth_mm < 0:
        raise ValueError("net_depth_mm must be a finite, non-negative number")
    if isinstance(efficiency, bool) or not isinstance(efficiency, (int, float)) or not math.isfinite(efficiency) or not 0 < efficiency <= 1:
        raise ValueError("efficiency must be greater than 0 and at most 1")
    return net_depth_mm / efficiency


def _stage_for(day_number, crop, variant):
    data = CROP_DATA[crop]
    if crop == "rice":
        previous = 0
        for name, stage in data["stages"].items():
            end = stage["end"][variant]
            if day_number <= end:
                return name, stage["guidance"], previous + 1, end
            previous = end
    else:
        for name, stage in data["stages"].items():
            if stage["start"] <= day_number <= stage["end"]:
                return name, stage["guidance"], stage["start"], stage["end"]
    raise ValueError("No crop stage exists for this day")


def build_schedule(payload, today=None):
    if not isinstance(payload, dict):
        raise ValueError({"form": "Request must be a JSON object."})
    crop = str(payload.get("crop", "")).strip().lower()
    if crop not in CROP_DATA:
        raise ValueError({"crop": "Verified stage data is currently available for Rice and Maize only; provide approved crop/variety stage data before scheduling another crop."})
    try:
        planting = date.fromisoformat(payload.get("planting_date", ""))
    except (TypeError, ValueError):
        raise ValueError({"planting_date": "Enter a planting date in YYYY-MM-DD format."})
    area = payload.get("area_acres")
    if isinstance(area, bool) or not isinstance(area, (int, float)) or not math.isfinite(area) or not 0 < area <= 100000:
        raise ValueError({"area_acres": "Enter a field size greater than 0 and at most 100,000 acres."})
    soil = payload.get("soil_type")
    soil_classes = {"Black Soil", "Cinder Soil", "Laterite Soil", "Peat Soil", "Yellow Soil"}
    if soil and (not isinstance(soil, str) or soil not in soil_classes):
        raise ValueError({"soil_type": "Choose a supported soil class or leave blank."})
    irrigation_method = payload.get("irrigation_method", "unspecified")
    if irrigation_method not in {"unspecified", "surface", "drip", "sprinkler"}:
        raise ValueError({"irrigation_method": "Choose unspecified, surface, drip, or sprinkler."})
    info = CROP_DATA[crop]
    variant = payload.get("duration_category", "")
    if crop == "rice":
        if variant not in info["duration_choices"]:
            raise ValueError({"duration_category": "Select short (105d), medium (135d), or long (150d) Tamil Nadu rice reference group."})
        duration = info["duration_choices"][variant]
        event_days = info["events"][variant]
    else:
        duration = info["duration_days"]
        event_days = info["events"]
    requested = payload.get("horizon", "full_season")
    if requested not in {"full_season", "next_7_days"}:
        raise ValueError({"horizon": "Choose full_season or next_7_days."})
    today = today or date.today()
    expected = planting + timedelta(days=duration - 1)
    weather = payload.get("weather")
    weather_status = {"status": "unavailable", "source": None, "forecast_timestamp": None}
    rain_by_date = {}
    if isinstance(weather, dict):
        try:
            stamped = datetime.fromisoformat(weather.get("fetched_at", "").replace("Z", "+00:00"))
            if stamped.tzinfo is None:
                raise ValueError("timestamp must include timezone")
            age = (datetime.now(timezone.utc) - stamped.astimezone(timezone.utc)).total_seconds()
            days = weather.get("daily", [])
            if age < 0 or age > 24 * 60 * 60 or not isinstance(days, list) or len(days) > 10:
                raise ValueError("stale or invalid forecast")
            checked_rain = {}
            for day in days:
                rainfall = float(day["precipitation_mm"])
                forecast_date = date.fromisoformat(day["date"])
                if not math.isfinite(rainfall) or rainfall < 0:
                    raise ValueError("invalid precipitation")
                checked_rain[forecast_date] = rainfall
            rain_by_date = checked_rain
            weather_status = {"status": "available", "source": weather.get("source", "Open-Meteo"), "forecast_timestamp": stamped.isoformat()}
        except (AttributeError, KeyError, TypeError, ValueError):
            weather_status = {"status": "stale_or_invalid", "source": weather.get("source", "Open-Meteo"), "forecast_timestamp": weather.get("fetched_at")}
    events = []
    for day_no in sorted(set(event_days + [duration])):
        stage, guidance, start, end = _stage_for(day_no, crop, variant)
        event_date = planting + timedelta(days=day_no - 1)
        if requested == "next_7_days" and not today <= event_date <= today + timedelta(days=6):
            continue
        forecast_rain = rain_by_date.get(event_date)
        action = "Inspect root-zone moisture and crop condition; irrigate only if field inspection indicates need."
        action_type = "planned_field_check"
        if day_no == duration:
            action = "Crop-cycle boundary: assess maturity and harvest readiness. This entry is not an irrigation instruction."
            action_type = "crop_cycle_boundary"
        if requested == "next_7_days" and day_no != duration and forecast_rain is not None and forecast_rain > 0:
            action = f"Forecast precipitation is {forecast_rain:g} mm. Recheck root-zone moisture after rain; defer irrigation only if field moisture is adequate."
            action_type = "weather_adjusted_suggestion"
        events.append({
            "date": event_date.isoformat(), "day_after_planting": day_no, "stage": stage,
            "stage_day_range": [start, end], "action_type": action_type,
            "action": action,
            "forecast_precipitation_mm": forecast_rain,
            "net_depth_mm": None, "gross_depth_mm": None, "water_volume_litres": None,
            "water_volume_cubic_metres": None,
            "notes": guidance + " No fixed application depth is prescribed by this schedule.",
            "status": "planned_estimate",
        })
    assumptions = [
        "Dates are planned estimates counted from the supplied planting/transplanting date; phenology shifts with cultivar, region, season and management.",
        "Forecast data is applied only to next-seven-days entries when supplied and fresh; it does not replace soil-moisture inspection.",
        "Soil image class is contextual only; it is not used to infer soil texture, moisture, pH or nutrients.",
        "No net/gross water amount is given because ET0, effective rainfall, soil water capacity, rooting depth and irrigation efficiency are not available.",
    ]
    if crop == "rice":
        assumptions.append("Rice duration group is a TNAU Tamil Nadu reference choice, not a universal variety recommendation.")
    stage_summaries = []
    previous_end = 0
    for name, stage_info in info["stages"].items():
        start_day = previous_end + 1 if crop == "rice" else stage_info["start"]
        end_day = stage_info["end"][variant] if crop == "rice" else stage_info["end"]
        stage_summaries.append({"name": name, "day_range": [start_day, end_day], "date_range": [(planting + timedelta(days=start_day - 1)).isoformat(), (planting + timedelta(days=end_day - 1)).isoformat()], "guidance": stage_info["guidance"]})
        previous_end = end_day
    return {
        "crop": info["display_name"], "crop_id": crop, "planting_date": planting.isoformat(),
        "duration_days": duration, "estimated_completion_date": expected.isoformat(),
        "area": {"value": area, "unit": "acre", "area_square_metres": area * ACRES_TO_SQM},
        "soil_type_context": soil, "irrigation_method": irrigation_method,
        "horizon": requested, "schedule": events,
        "weather": weather_status,
        "growth_stages": stage_summaries,
        "data_source": info["source"], "stage_basis": info["stage_basis"],
        "assumptions": assumptions,
        "limitations": ["This is a stage-based planning aid, not a sensor observation or automatic irrigation command.", "User-entered duration/crop details and local extension guidance take precedence where they differ."],
    }
