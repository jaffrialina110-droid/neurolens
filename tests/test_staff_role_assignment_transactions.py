"""SQLite tests for atomic staff-role assignment and audit rollback."""

import ast
from datetime import datetime
import secrets
import sqlite3
import unittest
import uuid
from pathlib import Path


class StreamlitStub:
    def __init__(self):
        self.errors = []

    def error(self, message):
        self.errors.append(message)


class StaffRoleAssignmentTransactionTests(unittest.TestCase):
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
        cls.streamlit = StreamlitStub()
        namespace = {
            "get_local_db": None,
            "sqlite3": sqlite3,
            "secrets": secrets,
            "datetime": datetime,
            "st": cls.streamlit,
        }
        exec(compile(module, str(app_path), "exec"), namespace)
        cls.transaction_helper = namespace["_execute_staff_change_with_audit"]

    def setUp(self):
        self.uri = f"file:neurolens_roles_{uuid.uuid4().hex}?mode=memory&cache=shared"
        self.anchor = sqlite3.connect(self.uri, uri=True)
        self.anchor.execute("""
            CREATE TABLE staff_members (
                id INTEGER PRIMARY KEY,
                user_id TEXT UNIQUE NOT NULL,
                role TEXT NOT NULL,
                status TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
        """)
        self.anchor.execute("""
            CREATE TABLE audit_logs (
                id TEXT PRIMARY KEY,
                user_id TEXT NOT NULL,
                action TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
        """)
        self.anchor.commit()
        self.streamlit.errors.clear()

        def get_local_db():
            return sqlite3.connect(self.uri, uri=True)

        type(self).transaction_helper.__globals__["get_local_db"] = get_local_db
        self.run_transaction = type(self).transaction_helper

    def tearDown(self):
        self.anchor.close()

    def assignment_query(self):
        return """
            INSERT INTO staff_members (user_id, role, status, created_at)
            VALUES (?, ?, 'active', ?)
            ON CONFLICT(user_id)
            DO UPDATE SET role = excluded.role, status = 'active'
        """

    def test_failed_precondition_prevents_assignment_and_audit(self):
        self.anchor.execute("""
            CREATE TABLE users (
                id TEXT PRIMARY KEY,
                active INTEGER NOT NULL
            )
        """)
        self.anchor.execute(
            "INSERT INTO users (id, active) VALUES (?, 0)",
            ("inactive-user",),
        )
        self.anchor.commit()

        result = self.run_transaction(
            self.assignment_query(),
            ("inactive-user", "Researcher", "now"),
            "owner-1",
            "staff_member_role_assigned",
            "SELECT 1 FROM users WHERE id = ? AND active = 1",
            ("inactive-user",),
        )
        self.assertFalse(result)
        self.assertEqual(
            self.anchor.execute("SELECT * FROM staff_members").fetchall(),
            [],
        )
        self.assertEqual(
            self.anchor.execute("SELECT * FROM audit_logs").fetchall(),
            [],
        )

    def test_satisfied_precondition_allows_atomic_assignment(self):
        self.anchor.execute("""
            CREATE TABLE users (
                id TEXT PRIMARY KEY,
                active INTEGER NOT NULL
            )
        """)
        self.anchor.execute(
            "INSERT INTO users (id, active) VALUES (?, 1)",
            ("active-user",),
        )
        self.anchor.commit()

        result = self.run_transaction(
            self.assignment_query(),
            ("active-user", "Researcher", "now"),
            "owner-1",
            "staff_member_role_assigned",
            "SELECT 1 FROM users WHERE id = ? AND active = 1",
            ("active-user",),
        )
        self.assertTrue(result)
        self.assertEqual(
            self.anchor.execute(
                "SELECT user_id, role FROM staff_members"
            ).fetchall(),
            [("active-user", "Researcher")],
        )
        self.assertEqual(
            self.anchor.execute(
                "SELECT action FROM audit_logs"
            ).fetchall(),
            [("staff_member_role_assigned",)],
        )

    def test_role_assignment_and_audit_commit_together(self):
        result = self.run_transaction(
            self.assignment_query(),
            ("staff-1", "Researcher", "now"),
            "owner-1",
            "staff_member_role_assigned",
        )
        self.assertTrue(result)
        self.assertEqual(
            self.anchor.execute(
                "SELECT user_id, role, status FROM staff_members"
            ).fetchall(),
            [("staff-1", "Researcher", "active")],
        )
        self.assertEqual(
            self.anchor.execute(
                "SELECT user_id, action FROM audit_logs"
            ).fetchall(),
            [("owner-1", "staff_member_role_assigned")],
        )

    def test_audit_failure_rolls_back_new_role_assignment(self):
        self.anchor.execute("""
            CREATE TRIGGER reject_audit BEFORE INSERT ON audit_logs
            BEGIN SELECT RAISE(ABORT, 'audit unavailable'); END
        """)
        self.anchor.commit()

        result = self.run_transaction(
            self.assignment_query(),
            ("staff-2", "Moderator", "now"),
            "owner-1",
            "staff_member_role_assigned",
        )
        self.assertFalse(result)
        self.assertEqual(
            self.anchor.execute("SELECT * FROM staff_members").fetchall(),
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

    def test_audit_failure_rolls_back_existing_role_change(self):
        self.anchor.execute(
            "INSERT INTO staff_members (user_id, role, status, created_at) "
            "VALUES (?, ?, ?, ?)",
            ("staff-3", "Researcher", "active", "before"),
        )
        self.anchor.execute("""
            CREATE TRIGGER reject_audit BEFORE INSERT ON audit_logs
            BEGIN SELECT RAISE(ABORT, 'audit unavailable'); END
        """)
        self.anchor.commit()

        result = self.run_transaction(
            self.assignment_query(),
            ("staff-3", "Admin", "after"),
            "owner-1",
            "staff_member_role_assigned",
        )
        self.assertFalse(result)
        self.assertEqual(
            self.anchor.execute(
                "SELECT role, status, created_at FROM staff_members "
                "WHERE user_id = ?",
                ("staff-3",),
            ).fetchone(),
            ("Researcher", "active", "before"),
        )
        self.assertEqual(
            self.anchor.execute("SELECT * FROM audit_logs").fetchall(),
            [],
        )


if __name__ == "__main__":
    unittest.main()
