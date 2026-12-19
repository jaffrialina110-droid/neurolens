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
            and node.name == "_execute_staff_project_change_with_audit"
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
            "_execute_staff_project_change_with_audit"
        ]

    def setUp(self):
        self.db_uri = f"file:neurolens_tx_{uuid.uuid4().hex}?mode=memory&cache=shared"
        self.anchor = sqlite3.connect(self.db_uri, uri=True)
        self.anchor.execute(
            "CREATE TABLE research_projects (id INTEGER PRIMARY KEY, title TEXT)"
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

        self.helper = self.transaction_helper.__globals__.copy()
        self.helper["get_local_db"] = get_local_db
        self.run_transaction = self.helper[
            "_execute_staff_project_change_with_audit"
        ]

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
        self.assertTrue(self.streamlit.errors)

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


if __name__ == "__main__":
    unittest.main()
