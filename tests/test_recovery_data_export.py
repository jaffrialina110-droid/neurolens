"""Tests for the Recovery Space personal export allowlist."""
import json
import unittest

from modules.recovery_data_export import build_recovery_data_export


class RecoveryDataExportTests(unittest.TestCase):
    def test_exports_only_user_facing_recovery_fields(self):
        checkins = [{
            "id": 1, "user_id": "private-user",
            "checkin_date": "2026-12-18", "mood": "Okay",
            "energy": "Moderate", "craving_level": 2,
            "sleep_quality": "Good", "support_preference": "No additional support right now",
            "created_at": "2026-12-18T09:00:00", "updated_at": "2026-12-18T09:00:00",
            "internal_secret": "NEVER_EXPORT",
        }]
        goals = [{
            "id": 2, "user_id": "private-user", "goal_key": "Build routine",
            "target_date": None, "status": "Active",
            "created_at": "2026-12-18T09:00:00", "updated_at": "2026-12-18T09:00:00",
        }]
        result = json.loads(build_recovery_data_export(checkins, goals))
        self.assertEqual(result["checkins"][0]["mood"], "Okay")
        self.assertEqual(result["goals"][0]["goal_key"], "Build routine")
        serialized = json.dumps(result)
        self.assertNotIn("private-user", serialized)
        self.assertNotIn("NEVER_EXPORT", serialized)
        self.assertNotIn('"user_id"', serialized)
        self.assertIn("not encrypted", result["notice"])

    def test_empty_export_is_valid(self):
        result = json.loads(build_recovery_data_export([], []))
        self.assertEqual(result["checkins"], [])
        self.assertEqual(result["goals"], [])

    def test_incomplete_records_are_rejected(self):
        with self.assertRaises(ValueError):
            build_recovery_data_export([{"mood": "Okay"}], [])


if __name__ == "__main__":
    unittest.main()
