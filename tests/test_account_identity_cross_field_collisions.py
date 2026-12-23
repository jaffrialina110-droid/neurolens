"""Tests preventing username/email cross-field identity collisions."""

import ast
import unittest
from pathlib import Path


class QueryResult:
    def __init__(self, row):
        self.row = row

    def fetchone(self):
        return self.row


class FakeConnection:
    def __init__(self, existing):
        self.existing = existing
        self.queries = []
        self.rolled_back = False

    def execute(self, query, values=()):
        self.queries.append((query, values))
        if "SELECT id FROM users" in query:
            return QueryResult(self.existing)
        return QueryResult(None)

    def rollback(self):
        self.rolled_back = True

    def commit(self):
        pass

    def close(self):
        pass


class RegistrationIdentityCollisionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        app_path = Path(__file__).resolve().parents[1] / "app.py"
        tree = ast.parse(app_path.read_text(encoding="utf-8"))
        cls.function = next(
            node for node in tree.body
            if isinstance(node, ast.FunctionDef)
            and node.name == "register_user"
        )
        cls.app_path = app_path

    def build(self, existing):
        connection = FakeConnection(existing)
        namespace = {
            "valid_email": lambda value: "@" in value and "." in value,
            "valid_password": lambda value: len(value) >= 10,
            "get_local_db": lambda: connection,
            "secrets": type("Secrets", (), {
                "token_hex": staticmethod(lambda n: "new-user-id")
            }),
            "hash_secret": lambda password: ("salt", "hashed"),
            "datetime": __import__("datetime").datetime,
            "sqlite3": __import__("sqlite3"),
        }
        module = ast.Module(body=[self.function], type_ignores=[])
        ast.fix_missing_locations(module)
        exec(compile(module, str(self.app_path), "exec"), namespace)
        return namespace["register_user"], connection

    def assert_collision_rejected(self, username, email):
        function, connection = self.build({"id": "existing-user"})
        result = function(username, email, "SecurePass123", "New User")

        self.assertEqual(
            result,
            (False, "Username or email is already registered.")
        )
        self.assertTrue(connection.rolled_back)
        self.assertEqual(len(connection.queries), 2)
        self.assertEqual(connection.queries[0][0], "BEGIN IMMEDIATE")
        query, values = connection.queries[1]
        self.assertIn("lower(username) IN", query)
        self.assertIn("lower(email) IN", query)
        self.assertEqual(values, (username, email, username, email))

    def test_username_matching_existing_email_is_rejected(self):
        self.assert_collision_rejected(
            "someone@example.com",
            "new@example.com",
        )

    def test_email_matching_existing_username_is_rejected(self):
        self.assert_collision_rejected(
            "new-user",
            "legacy-login@example.com",
        )


if __name__ == "__main__":
    unittest.main()
