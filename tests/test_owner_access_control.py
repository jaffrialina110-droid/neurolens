"""Regression tests for fail-closed NeuroLens owner authorization."""

import ast
import unittest
from pathlib import Path


class OwnerAccessControlTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        app_path = Path(__file__).resolve().parents[1] / "app.py"
        tree = ast.parse(app_path.read_text(encoding="utf-8"))
        cls.function = next(
            node for node in tree.body
            if isinstance(node, ast.FunctionDef)
            and node.name == "is_neurolens_owner"
        )
        cls.app_path = app_path

    def build(self, user, session_user_id, db_row=(1,), db_error=None,
              owner_email="owner@example.com"):
        class SessionState(dict):
            pass

        session = SessionState()
        if user is not None:
            session["user"] = user
        if session_user_id is not None:
            session["user_id"] = session_user_id

        class Connection:
            def __init__(self):
                self.closed = False

            def execute(self, query, params):
                if db_error:
                    raise db_error
                self.query = query
                self.params = params
                return self

            def fetchone(self):
                return db_row

            def close(self):
                self.closed = True

        connection = Connection()
        namespace = {
            "st": type("StreamlitStub", (), {"session_state": session})(),
            "get_owner_email": lambda: owner_email,
            "get_local_db": lambda: connection,
        }
        module = ast.Module(body=[self.function], type_ignores=[])
        ast.fix_missing_locations(module)
        exec(compile(module, str(self.app_path), "exec"), namespace)
        return namespace["is_neurolens_owner"], connection

    def test_missing_user_is_denied_without_database_access(self):
        function, connection = self.build(None, None)
        self.assertFalse(function())
        self.assertFalse(connection.closed)

    def test_email_mismatch_is_denied_before_database_access(self):
        function, connection = self.build(
            {"id": "u1", "email": "attacker@example.com"}, "u1"
        )
        self.assertFalse(function())
        self.assertFalse(connection.closed)

    def test_session_user_id_mismatch_is_denied(self):
        function, connection = self.build(
            {"id": "u1", "email": "owner@example.com"}, "u2"
        )
        self.assertFalse(function())
        self.assertFalse(connection.closed)

    def test_inactive_or_missing_database_owner_is_denied(self):
        function, connection = self.build(
            {"id": "u1", "email": "owner@example.com"}, "u1",
            db_row=None,
        )
        self.assertFalse(function())
        self.assertTrue(connection.closed)

    def test_database_failure_fails_closed(self):
        function, connection = self.build(
            {"id": "u1", "email": "owner@example.com"}, "u1",
            db_error=RuntimeError("database unavailable"),
        )
        self.assertFalse(function())
        self.assertTrue(connection.closed)

    def test_active_configured_owner_is_allowed(self):
        function, connection = self.build(
            {"id": "u1", "email": "OWNER@example.com"}, "u1"
        )
        self.assertTrue(function())
        self.assertTrue(connection.closed)
        self.assertEqual(
            connection.params, ("u1", "owner@example.com")
        )
        self.assertIn("active = 1", connection.query)


if __name__ == "__main__":
    unittest.main()
