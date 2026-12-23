"""Tests preventing username/email cross-field identity collisions."""

import ast
import unittest
from pathlib import Path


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
        calls = []

        def db_fetch_one(query, values):
            calls.append((query, values))
            return existing

        namespace = {
            "valid_email": lambda value: "@" in value and "." in value,
            "valid_password": lambda value: len(value) >= 10,
            "db_fetch_one": db_fetch_one,
        }
        module = ast.Module(body=[self.function], type_ignores=[])
        ast.fix_missing_locations(module)
        exec(compile(module, str(self.app_path), "exec"), namespace)
        return namespace["register_user"], calls

    def test_username_matching_existing_email_is_rejected(self):
        function, calls = self.build({"id": "existing-user"})

        result = function(
            "someone@example.com",
            "new@example.com",
            "SecurePass123",
            "New User",
        )

        self.assertEqual(
            result,
            (False, "Username or email is already registered.")
        )
        self.assertEqual(calls[0][1], (
            "someone@example.com",
            "new@example.com",
            "someone@example.com",
            "new@example.com",
        ))
        self.assertIn("lower(username) IN", calls[0][0])
        self.assertIn("lower(email) IN", calls[0][0])

    def test_email_matching_existing_username_is_rejected(self):
        function, calls = self.build({"id": "existing-user"})

        result = function(
            "new-user",
            "legacy-login",
            "SecurePass123",
            "New User",
        )

        self.assertEqual(
            result,
            (False, "Username or email is already registered.")
        )
        self.assertEqual(calls[0][1], (
            "new-user",
            "legacy-login",
            "new-user",
            "legacy-login",
        ))


if __name__ == "__main__":
    unittest.main()
