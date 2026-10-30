import unittest
from datetime import date
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from irrigation_scheduler.crop_schedule import build_schedule, volume_litres, gross_depth_mm


class CropScheduleTests(unittest.TestCase):
    def request(self, crop="maize", planting="2026-01-01", **extra):
        return {"crop": crop, "planting_date": planting, "area_acres": 1.0, "horizon": "full_season", **extra}

    def test_maize_full_schedule_exceeds_seven_days_and_ends_with_cycle(self):
        result = build_schedule(self.request(), today=date(2026, 1, 1))
        self.assertEqual(result["duration_days"], 95)
        self.assertEqual(result["estimated_completion_date"], "2026-04-05")
        self.assertEqual(max(item["day_after_planting"] for item in result["schedule"]), result["duration_days"])
        self.assertEqual([stage["day_range"] for stage in result["growth_stages"]], [[1, 14], [15, 39], [40, 65], [66, 95]])

    def test_rice_duration_groups_and_dates_differ(self):
        short = build_schedule(self.request("rice", duration_category="short"), today=date(2026, 1, 1))
        long = build_schedule(self.request("rice", duration_category="long"), today=date(2026, 1, 1))
        self.assertEqual(short["duration_days"], 105)
        self.assertEqual(long["duration_days"], 150)
        self.assertNotEqual(short["estimated_completion_date"], long["estimated_completion_date"])

    def test_next_seven_days_is_a_distinct_horizon_and_does_not_change_full_schedule(self):
        full = build_schedule(self.request(), today=date(2026, 1, 1))
        short = build_schedule(self.request(horizon="next_7_days"), today=date(2026, 1, 1))
        self.assertEqual([item["day_after_planting"] for item in short["schedule"]], [4])
        self.assertEqual(len(full["schedule"]), 7)

    def test_volume_units_and_efficiency(self):
        self.assertAlmostEqual(volume_litres(1, 1), 4046.8564224)
        self.assertAlmostEqual(volume_litres(10, 2) / 1000, 80.937128448)
        self.assertAlmostEqual(gross_depth_mm(10, 0.8), 12.5)

    def test_invalid_area_and_efficiency_boundaries(self):
        with self.assertRaises(ValueError):
            build_schedule(self.request(area_acres=0), today=date(2026, 1, 1))
        for efficiency in (0, -0.1, 1.01):
            with self.assertRaises(ValueError):
                gross_depth_mm(10, efficiency)

    def test_unknown_crop_requires_verified_crop_stage_data(self):
        with self.assertRaisesRegex(ValueError, "Verified stage data"):
            build_schedule(self.request("wheat"), today=date(2026, 1, 1))

    def test_rain_forecast_changes_short_term_suggestion_only(self):
        from datetime import datetime, timezone
        weather = {"source": "Open-Meteo", "fetched_at": datetime.now(timezone.utc).isoformat(), "daily": [{"date": "2026-01-04", "precipitation_mm": 8}]}
        plan = build_schedule(self.request(planting="2026-01-01", horizon="next_7_days", weather=weather), today=date(2026, 1, 1))
        self.assertEqual(plan["weather"]["status"], "available")
        event = next(item for item in plan["schedule"] if item["day_after_planting"] == 4)
        self.assertEqual(event["action_type"], "weather_adjusted_suggestion")

    def test_stale_weather_is_not_applied(self):
        weather = {"source": "Open-Meteo", "fetched_at": "2020-01-01T00:00:00+00:00", "daily": [{"date": "2026-01-04", "precipitation_mm": 8}]}
        plan = build_schedule(self.request(planting="2026-01-01", horizon="next_7_days", weather=weather), today=date(2026, 1, 1))
        self.assertEqual(plan["weather"]["status"], "stale_or_invalid")
        self.assertEqual(plan["schedule"][0]["action_type"], "planned_field_check")


if __name__ == "__main__":
    unittest.main()
