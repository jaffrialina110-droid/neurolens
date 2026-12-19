"""Functional fail-closed tests for live owner identity verification."""

import ast
import unittest
from pathlib import Path


class SessionStub:
    def __init__(self, state):
        self.session_state = state


class ConnectionStub:
    def __init__(self, row=None, execute_error=None, close_error=None):
        self.row = row
        self.execute_error = execute_error
        self.close_error = close_error
        self.closed = False
        self.calls = []

    def execute(self, query, params):
        self.calls.append((query, params))
        if self.execute_error:
            raise self.execute_error
        return self

    def fetchone(self):
        return self.row

    def close(self):
        self.closed = True
        if self.close_error:
            raise self.close_error


class OwnerIdentitySecurityTests(unittest.TestCase):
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

    def build(self, *, connection=None, connection_error=None, state=None):
        calls = []

        def get_local_db():
            calls.append("connect")
            if connection_error:
                raise connection_error
            return connection

        namespace = {
            "st": SessionStub(state or {
                "user": {"id": "owner-1", "email": "owner@example.com"},
                "user_id": "owner-1",
            }),
            "get_owner_email": lambda: "owner@example.com",
            "get_local_db": get_local_db,
        }
        module = ast.Module(body=[self.function], type_ignores=[])
        ast.fix_missing_locations(module)
        exec(compile(module, str(self.app_path), "exec"), namespace)
        return namespace["is_neurolens_owner"], calls

    def test_database_connection_failure_denies_owner_access(self):
        function, calls = self.build(connection_error=RuntimeError("db unavailable"))

        self.assertFalse(function())
        self.assertEqual(calls, ["connect"])

    def test_database_query_failure_denies_access_and_closes_connection(self):
        connection = ConnectionStub(execute_error=RuntimeError("query failed"))
        function, _ = self.build(connection=connection)

        self.assertFalse(function())
        self.assertTrue(connection.closed)

    def test_missing_or_inactive_database_identity_denies_access(self):
        connection = ConnectionStub(row=None)
        function, _ = self.build(connection=connection)

        self.assertFalse(function())
        self.assertTrue(connection.closed)

    def test_matching_active_database_identity_allows_owner_access(self):
        connection = ConnectionStub(row={"id": 1})
        function, _ = self.build(connection=connection)

        self.assertTrue(function())
        self.assertTrue(connection.closed)
        query, params = connection.calls[0]
        self.assertIn("active = 1", query)
        self.assertEqual(params, ("owner-1", "owner@example.com"))

    def test_session_identity_mismatch_denies_before_database_access(self):
        connection = ConnectionStub(row={"id": 1})
        function, calls = self.build(
            connection=connection,
            state={
                "user": {"id": "owner-1", "email": "owner@example.com"},
                "user_id": "different-user",
            },
        )

        self.assertFalse(function())
        self.assertEqual(calls, [])
        self.assertFalse(connection.closed)


if __name__ == "__main__":
    unittest.main()
