"""Regression tests for case-insensitive account identity ambiguity."""

import ast
import unittest
from pathlib import Path


class AuthenticationIdentityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        app_path = Path(__file__).resolve().parents[1] / "app.py"
        tree = ast.parse(app_path.read_text(encoding="utf-8"))
        cls.function = next(
            node for node in tree.body
            if isinstance(node, ast.FunctionDef)
            and node.name == "authenticate_user"
        )
        cls.app_path = app_path

    def build(self, matches):
        queries = []

        def db_fetch_all(query, values):
            queries.append((query, values))
            return matches

        namespace = {
            "db_fetch_all": db_fetch_all,
            "verify_secret": lambda supplied, salt, expected: supplied == "CorrectPass123",
        }
        module = ast.Module(body=[self.function], type_ignores=[])
        ast.fix_missing_locations(module)
        exec(compile(module, str(self.app_path), "exec"), namespace)
        return namespace["authenticate_user"], queries

    def test_ambiguous_case_insensitive_identity_is_rejected(self):
        function, queries = self.build([
            {
                "id": "user-a",
                "active": 1,
                "password_salt": "salt-a",
                "password_hash": "hash-a",
            },
            {
                "id": "user-b",
                "active": 1,
                "password_salt": "salt-b",
                "password_hash": "hash-b",
            },
        ])

        self.assertIsNone(function("AYNA", "CorrectPass123"))
        self.assertEqual(len(queries), 1)
        self.assertIn("LIMIT 2", queries[0][0])
        self.assertEqual(queries[0][1], ("ayna", "ayna"))

    def test_single_matching_identity_authenticates_normally(self):
        function, _ = self.build([{
            "id": "user-a",
            "username": "ayna",
            "email": "ayna@example.com",
            "display_name": "Ayna Jaffri",
            "role": "user",
            "active": 1,
            "password_salt": "salt-a",
            "password_hash": "hash-a",
        }])

        self.assertEqual(
            function("AYNA", "CorrectPass123"),
            {
                "id": "user-a",
                "username": "ayna",
                "email": "ayna@example.com",
                "display_name": "Ayna Jaffri",
                "role": "user",
            },
        )

    def test_inactive_single_match_remains_rejected(self):
        function, _ = self.build([{
            "id": "user-a",
            "active": 0,
            "password_salt": "salt-a",
            "password_hash": "hash-a",
        }])

        self.assertIsNone(function("ayna", "CorrectPass123"))


if __name__ == "__main__":
    unittest.main()
