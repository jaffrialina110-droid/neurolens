"""Tests for the Recovery Space personal export allowlist."""
import json
import sqlite3
import tempfile
import unittest
from pathlib import Path

from modules.recovery_space import list_checkins_for_export, list_recovery_goals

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


    def test_export_query_is_scoped_to_requested_user_and_includes_timestamps(self):
        with tempfile.TemporaryDirectory() as directory:
            database = str(Path(directory) / "recovery.sqlite3")

            def connection_factory():
                conn = sqlite3.connect(database)
                conn.row_factory = sqlite3.Row
                return conn

            with connection_factory() as conn:
                conn.execute("""
                    CREATE TABLE recovery_checkins (
                        id INTEGER PRIMARY KEY,
                        user_id TEXT NOT NULL,
                        checkin_date TEXT NOT NULL,
                        mood TEXT NOT NULL,
                        energy TEXT NOT NULL,
                        craving_level INTEGER,
                        sleep_quality TEXT NOT NULL,
                        support_preference TEXT NOT NULL,
                        created_at TEXT NOT NULL,
                        updated_at TEXT NOT NULL
                    )
                """)
                conn.executemany(
                    """
                    INSERT INTO recovery_checkins
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    [
                        (1, "user-a", "2026-12-20", "Okay", "Moderate", 1,
                         "Good", "No additional support right now", "created-a", "updated-a"),
                        (2, "user-b", "2026-12-21", "Difficult", "Low", 8,
                         "Low", "I would like coping ideas", "created-b", "updated-b"),
                    ],
                )
                conn.execute("""
                    CREATE TABLE recovery_goals (
                        id INTEGER PRIMARY KEY,
                        user_id TEXT NOT NULL,
                        goal_key TEXT NOT NULL,
                        target_date TEXT,
                        status TEXT NOT NULL,
                        created_at TEXT NOT NULL,
                        updated_at TEXT NOT NULL
                    )
                """)
                conn.executemany(
                    "INSERT INTO recovery_goals VALUES (?, ?, ?, ?, ?, ?, ?)",
                    [
                        (11, "user-a", "Build a steady daily routine", None,
                         "Active", "goal-created-a", "goal-updated-a"),
                        (12, "user-b", "Improve my sleep routine", None,
                         "Active", "goal-created-b", "goal-updated-b"),
                    ],
                )

            rows = list_checkins_for_export("user-a", connection_factory)
            goals = list_recovery_goals("user-a", connection_factory)
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0]["mood"], "Okay")
            self.assertEqual(rows[0]["created_at"], "created-a")
            self.assertEqual(rows[0]["updated_at"], "updated-a")
            self.assertNotIn("user_id", rows[0])
            self.assertNotIn("user-b", json.dumps(rows))
            self.assertEqual(len(goals), 1)
            self.assertEqual(goals[0]["goal_key"], "Build a steady daily routine")
            self.assertNotIn("user-b", json.dumps(goals))
            exported = json.loads(build_recovery_data_export(rows, goals))
            self.assertEqual(len(exported["checkins"]), 1)
            self.assertEqual(len(exported["goals"]), 1)
            self.assertNotIn("user-b", json.dumps(exported))

    def test_empty_export_is_valid(self):
        result = json.loads(build_recovery_data_export([], []))
        self.assertEqual(result["checkins"], [])
        self.assertEqual(result["goals"], [])

    def test_incomplete_records_are_rejected(self):
        with self.assertRaises(ValueError):
            build_recovery_data_export([{"mood": "Okay"}], [])


if __name__ == "__main__":
    unittest.main()
