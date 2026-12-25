"""Recovery Space account-isolation and deletion tests.

Run with: python -m unittest discover -s tests -v
Uses isolated in-memory SQLite and synthetic accounts only.
"""
import sqlite3
import unittest
from unittest.mock import patch
from datetime import date, timedelta

import modules.recovery_space as recovery_space_module

from modules.recovery_space import (
    ENERGY_OPTIONS,
    GOAL_OPTIONS,
    MOOD_OPTIONS,
    SUPPORT_OPTIONS,
    create_recovery_goal,
    delete_checkin,
    delete_recovery_goal,
    get_monthly_summary,
    get_weekly_summary,
    init_recovery_tables,
    list_checkins,
    list_recovery_goals,
    save_checkin,
    update_recovery_goal_status,
    _connection,
)


class RecoverySpacePrivacyTests(unittest.TestCase):
    def setUp(self):
        self.db_uri = f"file:neurolens_recovery_privacy_{id(self)}?mode=memory&cache=shared"
        self.anchor = sqlite3.connect(self.db_uri, uri=True)
        self.anchor.row_factory = sqlite3.Row
        self.anchor.execute("PRAGMA foreign_keys = ON")
        self.anchor.executescript("""
            CREATE TABLE users (
                id TEXT PRIMARY KEY,
                display_name TEXT NOT NULL
            );
            INSERT INTO users(id, display_name) VALUES
                ('user-a', 'User A'), ('user-b', 'User B');
        """)
        self.anchor.commit()
        init_recovery_tables(self.factory)

    def tearDown(self):
        self.anchor.close()

    def factory(self):
        conn = sqlite3.connect(self.db_uri, uri=True)
        conn.row_factory = sqlite3.Row
        return conn

    def save(self, user_id, when):
        save_checkin(
            user_id=user_id,
            checkin_date=when.isoformat(),
            mood=MOOD_OPTIONS[2],
            energy=ENERGY_OPTIONS[2],
            craving_level=3,
            sleep_quality=ENERGY_OPTIONS[3],
            support_preference=SUPPORT_OPTIONS[0],
            connection_factory=self.factory,
        )

    def test_render_redacts_database_initialization_errors(self):
        with patch.object(
            recovery_space_module,
            "init_recovery_tables",
            side_effect=sqlite3.OperationalError("private database path"),
        ), patch.object(recovery_space_module.st, "error") as show_error:
            recovery_space_module.render_recovery_space({"id": "user-a"})

        show_error.assert_called_once_with(
            "Recovery Space is temporarily unavailable. Please try again later."
        )
        self.assertNotIn("private database path", str(show_error.call_args))

    def test_checkin_listing_is_scoped_to_each_account(self):
        today = date.today()
        self.save("user-a", today)
        self.save("user-b", today - timedelta(days=1))

        a_rows = list_checkins("user-a", connection_factory=self.factory)
        b_rows = list_checkins("user-b", connection_factory=self.factory)

        self.assertEqual([r["checkin_date"] for r in a_rows], [today.isoformat()])
        self.assertEqual(
            [r["checkin_date"] for r in b_rows],
            [(today - timedelta(days=1)).isoformat()],
        )

    def test_duplicate_daily_checkin_updates_only_same_users_record(self):
        today = date.today().isoformat()
        self.save("user-a", date.today())
        self.save("user-b", date.today())
        save_checkin(
            "user-a", today, MOOD_OPTIONS[4], ENERGY_OPTIONS[4], 8,
            ENERGY_OPTIONS[4], SUPPORT_OPTIONS[1], self.factory,
        )

        a_row = list_checkins("user-a", connection_factory=self.factory)[0]
        b_row = list_checkins("user-b", connection_factory=self.factory)[0]
        self.assertEqual(a_row["mood"], MOOD_OPTIONS[4])
        self.assertEqual(a_row["craving_level"], 8)
        self.assertEqual(b_row["mood"], MOOD_OPTIONS[2])
        self.assertEqual(b_row["craving_level"], 3)

    def test_user_cannot_delete_another_users_checkin(self):
        self.save("user-a", date.today())
        self.assertFalse(delete_checkin(
            "user-b", date.today().isoformat(), self.factory
        ))
        self.assertEqual(len(list_checkins("user-a", connection_factory=self.factory)), 1)

    def test_goal_listing_and_mutations_are_account_scoped(self):
        goal_a = create_recovery_goal("user-a", GOAL_OPTIONS[0], connection_factory=self.factory)
        goal_b = create_recovery_goal("user-b", GOAL_OPTIONS[1], connection_factory=self.factory)

        self.assertEqual([g["id"] for g in list_recovery_goals("user-a", self.factory)], [goal_a])
        self.assertEqual([g["id"] for g in list_recovery_goals("user-b", self.factory)], [goal_b])
        self.assertFalse(update_recovery_goal_status("user-b", goal_a, "Completed", self.factory))
        self.assertFalse(delete_recovery_goal("user-b", goal_a, self.factory))
        self.assertEqual(list_recovery_goals("user-a", self.factory)[0]["status"], "Active")

    def test_owner_can_update_and_delete_own_goal(self):
        goal_id = create_recovery_goal("user-a", GOAL_OPTIONS[0], connection_factory=self.factory)
        self.assertTrue(update_recovery_goal_status("user-a", goal_id, "Completed", self.factory))
        self.assertEqual(list_recovery_goals("user-a", self.factory)[0]["status"], "Completed")
        self.assertTrue(delete_recovery_goal("user-a", goal_id, self.factory))
        self.assertEqual(list_recovery_goals("user-a", self.factory), [])

    def test_weekly_summary_contains_only_selected_users_entries(self):
        monday = date.today() - timedelta(days=date.today().weekday())
        self.save("user-a", monday)
        self.save("user-b", monday + timedelta(days=1))

        summary_a = get_weekly_summary("user-a", monday, self.factory)
        summary_b = get_weekly_summary("user-b", monday, self.factory)
        self.assertEqual(summary_a["checkin_count"], 1)
        self.assertEqual(summary_b["checkin_count"], 1)
        self.assertEqual(summary_a["average_craving"], 3.0)
        self.assertEqual(summary_b["average_craving"], 3.0)

    def test_monthly_summary_is_scoped_to_selected_user(self):
        today = date.today()
        self.save("user-a", today)
        self.save("user-b", today - timedelta(days=1))

        summary_a = get_monthly_summary("user-a", today.year, today.month, self.factory)
        summary_b = get_monthly_summary("user-b", today.year, today.month, self.factory)
        self.assertEqual(summary_a["checkin_count"], 1)
        self.assertEqual(summary_b["checkin_count"], 1)

    def test_recovery_connection_enables_foreign_keys_for_custom_factories(self):
        with _connection(self.factory) as conn:
            enabled = conn.execute("PRAGMA foreign_keys").fetchone()[0]
        self.assertEqual(enabled, 1)

    def test_account_deletion_cascades_only_deleted_users_recovery_data(self):
        self.save("user-a", date.today())
        self.save("user-b", date.today())
        create_recovery_goal("user-a", GOAL_OPTIONS[0], connection_factory=self.factory)
        create_recovery_goal("user-b", GOAL_OPTIONS[1], connection_factory=self.factory)

        with _connection(self.factory) as conn:
            conn.execute("DELETE FROM users WHERE id = 'user-a'")
            remaining_a_checkins = conn.execute(
                "SELECT COUNT(*) FROM recovery_checkins WHERE user_id='user-a'"
            ).fetchone()[0]
            remaining_a_goals = conn.execute(
                "SELECT COUNT(*) FROM recovery_goals WHERE user_id='user-a'"
            ).fetchone()[0]
            remaining_b_checkins = conn.execute(
                "SELECT COUNT(*) FROM recovery_checkins WHERE user_id='user-b'"
            ).fetchone()[0]
            remaining_b_goals = conn.execute(
                "SELECT COUNT(*) FROM recovery_goals WHERE user_id='user-b'"
            ).fetchone()[0]
            remaining_b_account = conn.execute(
                "SELECT COUNT(*) FROM users WHERE id='user-b'"
            ).fetchone()[0]

        self.assertEqual(remaining_a_checkins, 0)
        self.assertEqual(remaining_a_goals, 0)
        self.assertEqual(remaining_b_checkins, 1)
        self.assertEqual(remaining_b_goals, 1)
        self.assertEqual(remaining_b_account, 1)

    def test_checkin_and_goal_dates_require_canonical_iso_format(self):
        invalid_dates = ["2026-2-01", "20260201", "not-a-date", " 2026-02-01 "]
        for invalid in invalid_dates:
            with self.subTest(value=invalid):
                with self.assertRaises(ValueError):
                    save_checkin(
                        "user-a", invalid, MOOD_OPTIONS[0], ENERGY_OPTIONS[0],
                        None, ENERGY_OPTIONS[0], SUPPORT_OPTIONS[0], self.factory,
                    )
                with self.assertRaises(ValueError):
                    create_recovery_goal(
                        "user-a", GOAL_OPTIONS[0], target_date=invalid,
                        connection_factory=self.factory,
                    )

    def test_month_summary_rejects_boolean_calendar_values(self):
        with self.assertRaisesRegex(ValueError, "Month"):
            get_monthly_summary("user-a", 2026, True, self.factory)
        with self.assertRaisesRegex(ValueError, "Year"):
            get_monthly_summary("user-a", True, 1, self.factory)

    def test_database_triggers_reject_invalid_checkin_and_goal_writes(self):
        conn = self.factory()
        try:
            with self.assertRaisesRegex(sqlite3.IntegrityError, "Invalid recovery check-in"):
                conn.execute(
                    """
                    INSERT INTO recovery_checkins
                    (user_id, checkin_date, mood, energy, craving_level, sleep_quality, support_preference)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    ("user-a", "2026-02-30", MOOD_OPTIONS[0], ENERGY_OPTIONS[0],
                     2, ENERGY_OPTIONS[0], SUPPORT_OPTIONS[0]),
                )
            with self.assertRaisesRegex(sqlite3.IntegrityError, "Invalid recovery check-in"):
                conn.execute(
                    """
                    INSERT INTO recovery_checkins
                    (user_id, checkin_date, mood, energy, craving_level, sleep_quality, support_preference)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    ("user-a", "2026-02-01", MOOD_OPTIONS[0], ENERGY_OPTIONS[0],
                     11, ENERGY_OPTIONS[0], SUPPORT_OPTIONS[0]),
                )
            with self.assertRaisesRegex(sqlite3.IntegrityError, "Invalid recovery goal"):
                conn.execute(
                    "INSERT INTO recovery_goals (user_id, goal_key) VALUES (?, ?)",
                    ("user-a", "Unapproved goal"),
                )
        finally:
            conn.close()

    def test_database_triggers_reject_invalid_updates(self):
        self.save("user-a", date.today())
        goal_id = create_recovery_goal(
            "user-a", GOAL_OPTIONS[0], connection_factory=self.factory
        )
        conn = self.factory()
        try:
            with self.assertRaisesRegex(sqlite3.IntegrityError, "Invalid recovery check-in"):
                conn.execute(
                    "UPDATE recovery_checkins SET mood = ? WHERE user_id = ?",
                    ("Unapproved mood", "user-a"),
                )
            with self.assertRaisesRegex(sqlite3.IntegrityError, "Invalid recovery goal"):
                conn.execute(
                    "UPDATE recovery_goals SET status = ? WHERE id = ?",
                    ("Deleted", goal_id),
                )
            with self.assertRaisesRegex(sqlite3.IntegrityError, "Invalid recovery goal"):
                conn.execute(
                    "UPDATE recovery_goals SET target_date = ? WHERE id = ?",
                    ("2026-02-30", goal_id),
                )
        finally:
            conn.close()

    def test_boolean_craving_score_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "between 0 and 10"):
            save_checkin(
                "user-a", date.today().isoformat(), MOOD_OPTIONS[0],
                ENERGY_OPTIONS[0], True, ENERGY_OPTIONS[0],
                SUPPORT_OPTIONS[0], self.factory,
            )

    def test_blank_user_ids_are_rejected_for_private_data_operations(self):
        with self.assertRaisesRegex(ValueError, "signed-in user"):
            list_checkins("", connection_factory=self.factory)
        with self.assertRaisesRegex(ValueError, "signed-in user"):
            list_recovery_goals("", connection_factory=self.factory)
        with self.assertRaisesRegex(ValueError, "signed-in user"):
            save_checkin(
                "", date.today().isoformat(), MOOD_OPTIONS[0], ENERGY_OPTIONS[0],
                None, ENERGY_OPTIONS[0], SUPPORT_OPTIONS[0], self.factory,
            )


if __name__ == "__main__":
    unittest.main()
