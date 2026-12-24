"""SQLite transaction tests for staff research-project audit writes."""

import ast
from datetime import datetime
import secrets
import sqlite3
import unittest
import uuid
from pathlib import Path


class _StreamlitStub:
    def __init__(self):
        self.errors = []

    def error(self, message):
        self.errors.append(message)


class AtomicStaffProjectTransactionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        app_path = Path(__file__).resolve().parents[1] / "app.py"
        tree = ast.parse(app_path.read_text(encoding="utf-8"))
        helper = next(
            node for node in tree.body
            if isinstance(node, ast.FunctionDef)
            and node.name == "_execute_staff_change_with_audit"
        )
        module = ast.Module(body=[helper], type_ignores=[])
        ast.fix_missing_locations(module)
        cls.streamlit = _StreamlitStub()
        namespace = {
            "get_local_db": None,
            "sqlite3": sqlite3,
            "secrets": secrets,
            "datetime": datetime,
            "st": cls.streamlit,
        }
        exec(compile(module, str(app_path), "exec"), namespace)
        cls.transaction_helper = namespace[
            "_execute_staff_change_with_audit"
        ]

    def setUp(self):
        self.db_uri = f"file:neurolens_tx_{uuid.uuid4().hex}?mode=memory&cache=shared"
        self.anchor = sqlite3.connect(self.db_uri, uri=True)
        self.anchor.execute(
            "CREATE TABLE research_projects (id INTEGER PRIMARY KEY, title TEXT)"
        )
        self.anchor.execute(
            """CREATE TABLE staff_tasks (
                id INTEGER PRIMARY KEY,
                title TEXT,
                description TEXT,
                category TEXT,
                assigned_to TEXT,
                status TEXT NOT NULL,
                created_by TEXT,
                created_at TEXT,
                updated_at TEXT NOT NULL
            )"""
        )
        self.anchor.execute(
            """CREATE TABLE audit_logs (
                id TEXT PRIMARY KEY,
                user_id TEXT NOT NULL,
                action TEXT NOT NULL,
                created_at TEXT NOT NULL
            )"""
        )
        self.anchor.commit()
        self.streamlit.errors.clear()

        def get_local_db():
            return sqlite3.connect(self.db_uri, uri=True)

        transaction_helper = type(self).transaction_helper
        transaction_helper.__globals__["get_local_db"] = get_local_db
        self.run_transaction = transaction_helper

    def tearDown(self):
        self.anchor.close()

    def test_project_write_and_audit_commit_together(self):
        result = self.run_transaction(
            "INSERT INTO research_projects (title) VALUES (?)",
            ("Study A",),
            "staff-1",
            "staff_research_project_created",
        )

        self.assertTrue(result)
        self.assertEqual(
            self.anchor.execute(
                "SELECT title FROM research_projects"
            ).fetchall(),
            [("Study A",)],
        )
        self.assertEqual(
            self.anchor.execute(
                "SELECT user_id, action FROM audit_logs"
            ).fetchall(),
            [("staff-1", "staff_research_project_created")],
        )

    def test_audit_failure_rolls_back_project_write(self):
        self.anchor.execute(
            """CREATE TRIGGER reject_audit BEFORE INSERT ON audit_logs
            BEGIN SELECT RAISE(ABORT, 'audit unavailable'); END"""
        )
        self.anchor.commit()

        result = self.run_transaction(
            "INSERT INTO research_projects (title) VALUES (?)",
            ("Study B",),
            "staff-1",
            "staff_research_project_created",
        )

        self.assertFalse(result)
        self.assertEqual(
            self.anchor.execute(
                "SELECT title FROM research_projects"
            ).fetchall(),
            [],
        )
        self.assertEqual(
            self.anchor.execute("SELECT * FROM audit_logs").fetchall(),
            [],
        )
        self.assertEqual(
            self.streamlit.errors,
            [
                "The staff operation could not be completed. "
                "Please try again or contact support."
            ],
        )

    def test_task_creation_and_audit_commit_together(self):
        result = self.run_transaction(
            """INSERT INTO staff_tasks
            (title, description, category, assigned_to, status,
             created_by, created_at, updated_at)
            VALUES (?, ?, ?, ?, 'Pending', ?, ?, ?)""",
            ("Review paper", "Read abstract", "Research", "staff-2",
             "staff-1", "now", "now"),
            "staff-1",
            "staff_task_created",
        )

        self.assertTrue(result)
        self.assertEqual(
            self.anchor.execute(
                "SELECT title, assigned_to, status FROM staff_tasks"
            ).fetchall(),
            [("Review paper", "staff-2", "Pending")],
        )
        self.assertEqual(
            self.anchor.execute(
                "SELECT user_id, action FROM audit_logs"
            ).fetchall(),
            [("staff-1", "staff_task_created")],
        )

    def test_task_creation_audit_failure_rolls_back_task(self):
        self.anchor.execute(
            """CREATE TRIGGER reject_audit BEFORE INSERT ON audit_logs
            BEGIN SELECT RAISE(ABORT, 'audit unavailable'); END"""
        )
        self.anchor.commit()

        result = self.run_transaction(
            """INSERT INTO staff_tasks
            (title, description, category, assigned_to, status,
             created_by, created_at, updated_at)
            VALUES (?, ?, ?, ?, 'Pending', ?, ?, ?)""",
            ("Review paper", "Read abstract", "Research", "staff-2",
             "staff-1", "now", "now"),
            "staff-1",
            "staff_task_created",
        )

        self.assertFalse(result)
        self.assertEqual(
            self.anchor.execute("SELECT * FROM staff_tasks").fetchall(),
            [],
        )
        self.assertEqual(
            self.anchor.execute("SELECT * FROM audit_logs").fetchall(),
            [],
        )

    def test_task_status_and_audit_commit_together(self):
        self.anchor.execute(
            "INSERT INTO staff_tasks (status, updated_at) VALUES (?, ?)",
            ("Pending", "before"),
        )
        self.anchor.commit()

        result = self.run_transaction(
            "UPDATE staff_tasks SET status = ?, updated_at = ? WHERE id = ?",
            ("Completed", "after", 1),
            "staff-1",
            "staff_task_status_updated",
        )

        self.assertTrue(result)
        self.assertEqual(
            self.anchor.execute(
                "SELECT status, updated_at FROM staff_tasks WHERE id = 1"
            ).fetchone(),
            ("Completed", "after"),
        )
        self.assertEqual(
            self.anchor.execute(
                "SELECT user_id, action FROM audit_logs"
            ).fetchall(),
            [("staff-1", "staff_task_status_updated")],
        )

    def test_task_audit_failure_rolls_back_status_change(self):
        self.anchor.execute(
            "INSERT INTO staff_tasks (status, updated_at) VALUES (?, ?)",
            ("Pending", "before"),
        )
        self.anchor.execute(
            """CREATE TRIGGER reject_audit BEFORE INSERT ON audit_logs
            BEGIN SELECT RAISE(ABORT, 'audit unavailable'); END"""
        )
        self.anchor.commit()

        result = self.run_transaction(
            "UPDATE staff_tasks SET status = ?, updated_at = ? WHERE id = ?",
            ("Completed", "after", 1),
            "staff-1",
            "staff_task_status_updated",
        )

        self.assertFalse(result)
        self.assertEqual(
            self.anchor.execute(
                "SELECT status, updated_at FROM staff_tasks WHERE id = 1"
            ).fetchone(),
            ("Pending", "before"),
        )
        self.assertEqual(
            self.anchor.execute("SELECT * FROM audit_logs").fetchall(),
            [],
        )

    def test_missing_project_update_does_not_create_audit_entry(self):
        result = self.run_transaction(
            "UPDATE research_projects SET title = ? WHERE id = ?",
            ("Missing", 999),
            "staff-1",
            "staff_research_project_updated",
        )

        self.assertFalse(result)
        self.assertEqual(
            self.anchor.execute("SELECT * FROM audit_logs").fetchall(),
            [],
        )



    def test_unassigned_staff_cannot_update_task_or_create_audit(self):
        self.anchor.execute(
            """INSERT INTO staff_tasks
            (status, updated_at, assigned_to) VALUES (?, ?, ?)""",
            ("Pending", "before", "staff-2"),
        )
        self.anchor.commit()

        result = self.run_transaction(
            """UPDATE staff_tasks SET status = ?, updated_at = ?
            WHERE id = ? AND assigned_to = ?""",
            ("Completed", "after", 1, "staff-1"),
            "staff-1",
            "staff_task_status_updated",
        )

        self.assertFalse(result)
        self.assertEqual(
            self.anchor.execute(
                "SELECT status, updated_at FROM staff_tasks WHERE id = 1"
            ).fetchone(),
            ("Pending", "before"),
        )
        self.assertEqual(
            self.anchor.execute("SELECT * FROM audit_logs").fetchall(),
            [],
        )

    def test_task_status_audit_failure_rolls_back_update(self):
        self.anchor.execute(
            "INSERT INTO staff_tasks (status, updated_at) VALUES (?, ?)",
            ("Pending", "before"),
        )
        self.anchor.execute(
            """CREATE TRIGGER reject_audit BEFORE INSERT ON audit_logs
            BEGIN SELECT RAISE(ABORT, 'audit unavailable'); END"""
        )
        self.anchor.commit()

        result = self.run_transaction(
            "UPDATE staff_tasks SET status = ?, updated_at = ? WHERE id = ?",
            ("Completed", "after", 1),
            "staff-1",
            "staff_task_status_updated",
        )

        self.assertFalse(result)
        self.assertEqual(
            self.anchor.execute(
                "SELECT status, updated_at FROM staff_tasks WHERE id = 1"
            ).fetchone(),
            ("Pending", "before"),
        )
        self.assertEqual(
            self.anchor.execute("SELECT * FROM audit_logs").fetchall(),
            [],
        )

if __name__ == "__main__":
    unittest.main()
