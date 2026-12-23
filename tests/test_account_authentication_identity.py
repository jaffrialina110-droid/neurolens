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

        verification_calls = []

        def verify_secret(supplied, salt, expected):
            verification_calls.append((supplied, salt, expected))
            return supplied == "CorrectPass123"

        namespace = {
            "db_fetch_all": db_fetch_all,
            "verify_secret": verify_secret,
        }
        module = ast.Module(body=[self.function], type_ignores=[])
        ast.fix_missing_locations(module)
        exec(compile(module, str(self.app_path), "exec"), namespace)
        return namespace["authenticate_user"], queries, verification_calls

    def test_ambiguous_case_insensitive_identity_is_rejected(self):
        function, queries, verification_calls = self.build([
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
        self.assertEqual(len(verification_calls), 1)
        self.assertEqual(
            verification_calls[0][1:],
            (
                "6f2a9c1d4b7e8053a1c6d9f20e4b7a8c",
                "39294eb5cb0111c1810d18073cd27cc1ef6d268fad12da8f7a13710e2e1ab08e",
            ),
        )

    def test_unknown_identifier_runs_dummy_password_verification(self):
        function, _, calls = self.build([])

        self.assertIsNone(function("unknown-user", "WrongPass123"))
        self.assertEqual(len(calls), 1)
        self.assertEqual(
            calls[0][1:],
            (
                "6f2a9c1d4b7e8053a1c6d9f20e4b7a8c",
                "39294eb5cb0111c1810d18073cd27cc1ef6d268fad12da8f7a13710e2e1ab08e",
            ),
        )

    def test_single_matching_identity_authenticates_normally(self):
        function, _, _calls = self.build([{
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
        function, _, calls = self.build([{
            "id": "user-a",
            "active": 0,
            "password_salt": "salt-a",
            "password_hash": "hash-a",
        }])

        self.assertIsNone(function("ayna", "CorrectPass123"))
        self.assertEqual(len(calls), 1)
        self.assertEqual(calls[0][1:], ("salt-a", "hash-a"))


if __name__ == "__main__":
    unittest.main()
