"""Runtime tests for backward-compatible appointment schema repair."""
import ast
import os
import sqlite3
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
import secrets


ROOT = Path(__file__).resolve().parents[1]
APP_SOURCE = (ROOT / "app.py").read_text(encoding="utf-8")


def extract_appointment_functions():
    tree = ast.parse(APP_SOURCE, filename="app.py")
    names = {
        "initialize_appointment_table",
        "create_appointment_request",
        "get_user_appointments",
    }
    selected = [
        node for node in tree.body
        if isinstance(node, ast.FunctionDef) and node.name in names
    ]
    if {node.name for node in selected} != names:
        raise AssertionError("Appointment functions are missing")
    module = ast.Module(body=selected, type_ignores=[])
    ast.fix_missing_locations(module)
    return compile(module, "app.py", "exec")


class AppointmentSchemaRuntimeTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.database = os.path.join(self.temp_dir.name, "appointments.sqlite3")
        self.session_state = {
            "authenticated": True,
            "user_id": "legacy-account-A",
        }
        self.st = SimpleNamespace(session_state=self.session_state)

        def connect():
            connection = sqlite3.connect(self.database)
            connection.row_factory = sqlite3.Row
            return connection

        def db_execute(query, values=()):
            connection = connect()
            try:
                connection.execute(query, values)
                connection.commit()
                return True
            except sqlite3.Error:
                connection.rollback()
                return False
            finally:
                connection.close()

        def db_fetch_all(query, values=()):
            connection = connect()
            try:
                return [
                    dict(row)
                    for row in connection.execute(query, values).fetchall()
                ]
            finally:
                connection.close()

        self.namespace = {
            "require_login": lambda: self.session_state.get("authenticated") is True,
            "st": self.st,
            "db_execute": db_execute,
            "db_fetch_all": db_fetch_all,
            "datetime": datetime,
            "secrets": secrets,
        }
        exec(extract_appointment_functions(), self.namespace)

    def tearDown(self):
        self.temp_dir.cleanup()

    def create_legacy_text_id_schema(self):
        connection = sqlite3.connect(self.database)
        connection.execute(
            """
            CREATE TABLE appointment_requests (
                id TEXT PRIMARY KEY,
                user_id TEXT NOT NULL,
                purpose TEXT NOT NULL,
                preferred_date TEXT,
                preferred_time TEXT,
                contact_method TEXT,
                status TEXT NOT NULL DEFAULT 'pending',
                created_at TEXT NOT NULL
            )
            """
        )
        connection.commit()
        connection.close()

    def test_unknown_legacy_states_are_not_replaced_with_new_defaults(self):
        self.create_legacy_text_id_schema()
        connection = sqlite3.connect(self.database)
        connection.execute(
            """
            INSERT INTO appointment_requests
            (id, user_id, purpose, status, created_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            ("historical-cancelled", "legacy-account-A", "Old request",
             "cancelled", "2026-01-01"),
        )
        connection.commit()
        connection.close()

        self.assertTrue(self.namespace["initialize_appointment_table"]())
        rows = self.namespace["get_user_appointments"]("legacy-account-A")
        historical = next(row for row in rows if row["id"] == "historical-cancelled")
        self.assertEqual(historical["status"], "cancelled")
        self.assertIsNone(historical["appointment_status"])
        self.assertIsNone(historical["payment_status"])

        # A newly submitted request still receives explicit initial states.
        self.assertTrue(self.submit())
        rows = self.namespace["get_user_appointments"]("legacy-account-A")
        new_row = next(row for row in rows if row["purpose"] == "Research Guidance")
        self.assertEqual(new_row["appointment_status"], "Pending")
        self.assertEqual(new_row["payment_status"], "Not paid")

    def create_legacy_integer_id_schema(self):
        connection = sqlite3.connect(self.database)
        connection.execute(
            """
            CREATE TABLE appointment_requests (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                purpose TEXT NOT NULL,
                preferred_date TEXT NOT NULL,
                preferred_time TEXT NOT NULL,
                contact_method TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
            """
        )
        connection.commit()
        connection.close()

    def submit(self, user_id="legacy-account-A"):
        return self.namespace["create_appointment_request"](
            user_id,
            "Research Guidance",
            "2026-12-10",
            "14:00",
            "Email",
            "Discuss research methods",
            "0",
        )

    def test_legacy_text_id_schema_is_extended_without_losing_existing_rows(self):
        self.create_legacy_text_id_schema()
        connection = sqlite3.connect(self.database)
        connection.execute(
            """
            INSERT INTO appointment_requests
            (id, user_id, purpose, created_at)
            VALUES (?, ?, ?, ?)
            """,
            ("existing-1", "legacy-account-A", "Existing request", "2026-01-01"),
        )
        connection.commit()
        connection.close()

        self.namespace["initialize_appointment_table"]()
        self.assertTrue(self.submit())
        rows = self.namespace["get_user_appointments"]("legacy-account-A")
        self.assertEqual(len(rows), 2)
        new_row = next(row for row in rows if row["purpose"] == "Research Guidance")
        self.assertTrue(new_row["id"])
        self.assertEqual(new_row["message"], "Discuss research methods")
        self.assertEqual(new_row["payment_status"], "Not paid")
        self.assertEqual(new_row["appointment_status"], "Pending")

    def test_legacy_integer_primary_key_schema_remains_compatible(self):
        self.create_legacy_integer_id_schema()
        self.assertTrue(self.submit())
        rows = self.namespace["get_user_appointments"]("legacy-account-A")
        self.assertEqual(len(rows), 1)
        self.assertIsInstance(rows[0]["id"], int)
        self.assertEqual(rows[0]["user_id"], "legacy-account-A")

    def test_schema_repair_failure_blocks_create_and_read(self):
        self.create_legacy_text_id_schema()
        original_db_execute = self.namespace["db_execute"]

        def fail_additive_migration(query, values=()):
            if query.strip().upper().startswith("ALTER TABLE"):
                return False
            return original_db_execute(query, values)

        self.namespace["db_execute"] = fail_additive_migration
        self.assertFalse(self.submit())
        self.assertEqual(
            self.namespace["get_user_appointments"]("legacy-account-A"),
            [],
        )

        connection = sqlite3.connect(self.database)
        try:
            columns = {
                row[1]
                for row in connection.execute(
                    "PRAGMA table_info(appointment_requests)"
                )
            }
            self.assertNotIn("message", columns)
            self.assertEqual(
                connection.execute(
                    "SELECT COUNT(*) FROM appointment_requests"
                ).fetchone()[0],
                0,
            )
        finally:
            connection.close()

    def test_an_account_cannot_create_or_read_another_accounts_requests(self):
        self.create_legacy_text_id_schema()
        self.assertTrue(self.submit())
        self.session_state["user_id"] = "legacy-account-B"
        self.assertFalse(self.submit("legacy-account-A"))
        self.assertEqual(
            self.namespace["get_user_appointments"]("legacy-account-A"),
            [],
        )

    def test_unauthenticated_session_cannot_create_or_read_requests(self):
        self.create_legacy_text_id_schema()
        self.session_state["authenticated"] = False
        self.assertFalse(self.submit())
        self.assertEqual(
            self.namespace["get_user_appointments"]("legacy-account-A"),
            [],
        )


    def test_partial_schema_repair_fails_closed_and_can_be_retried(self):
        self.create_legacy_text_id_schema()
        connection = sqlite3.connect(self.database)
        connection.execute(
            """
            INSERT INTO appointment_requests
            (id, user_id, purpose, status, created_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            ("existing-partial", "legacy-account-A", "Existing request",
             "cancelled", "2026-01-01"),
        )
        connection.commit()
        connection.close()

        original_db_execute = self.namespace["db_execute"]
        attempted_additions = []

        def fail_second_additive_column(query, values=()):
            if query.strip().upper().startswith("ALTER TABLE"):
                attempted_additions.append(query)
                if len(attempted_additions) == 2:
                    return False
            return original_db_execute(query, values)

        self.namespace["db_execute"] = fail_second_additive_column
        self.assertFalse(self.submit())
        self.assertEqual(len(attempted_additions), 2)
        self.assertEqual(
            self.namespace["get_user_appointments"]("legacy-account-A"),
            [],
        )

        # The first additive column may already exist. A later run must
        # safely complete the remaining columns without rebuilding the table.
        self.namespace["db_execute"] = original_db_execute
        self.assertTrue(self.namespace["initialize_appointment_table"]())
        rows = self.namespace["get_user_appointments"]("legacy-account-A")
        historical = next(row for row in rows if row["id"] == "existing-partial")
        self.assertEqual(historical["status"], "cancelled")
        self.assertIsNone(historical["appointment_status"])
        self.assertIsNone(historical["payment_status"])

        self.assertTrue(self.submit())
        rows = self.namespace["get_user_appointments"]("legacy-account-A")
        new_row = next(row for row in rows if row["purpose"] == "Research Guidance")
        self.assertEqual(new_row["appointment_status"], "Pending")
        self.assertEqual(new_row["payment_status"], "Not paid")


if __name__ == "__main__":
    unittest.main()
