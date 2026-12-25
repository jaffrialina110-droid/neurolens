"""Regression tests for bounded direct authentication helper inputs."""

import ast
import unittest
from pathlib import Path


class AuthenticationInputBoundsTests(unittest.TestCase):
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

    def build(self, matches=None):
        queries = []
        verifications = []

        def db_fetch_all(query, values):
            queries.append((query, values))
            return matches or []

        def verify_secret(password, salt, expected):
            verifications.append((password, salt, expected))
            return True

        namespace = {
            "db_fetch_all": db_fetch_all,
            "verify_secret": verify_secret,
        }
        module = ast.Module(body=[self.function], type_ignores=[])
        ast.fix_missing_locations(module)
        exec(compile(module, str(self.app_path), "exec"), namespace)
        return namespace["authenticate_user"], queries, verifications

    def test_oversized_identifier_is_rejected_before_database_access(self):
        function, queries, verifications = self.build()
        self.assertIsNone(function("a" * 255, "SecurePass123"))
        self.assertEqual(queries, [])
        self.assertEqual(verifications, [])

    def test_oversized_password_is_rejected_before_database_or_hash_work(self):
        function, queries, verifications = self.build()
        self.assertIsNone(function("ayna", "A" * 129))
        self.assertEqual(queries, [])
        self.assertEqual(verifications, [])

    def test_non_string_inputs_are_rejected_safely(self):
        function, queries, verifications = self.build()
        self.assertIsNone(function(None, "SecurePass123"))
        self.assertIsNone(function("ayna", None))
        self.assertEqual(queries, [])
        self.assertEqual(verifications, [])

    def test_maximum_length_inputs_reach_normal_authentication_path(self):
        function, queries, verifications = self.build()
        identifier = "a" * 254
        password = "P" * 128
        self.assertIsNone(function(identifier, password))
        self.assertEqual(len(queries), 1)
        self.assertEqual(queries[0][1], (identifier, identifier))
        self.assertEqual(len(verifications), 1)
        self.assertEqual(verifications[0][0], password)


if __name__ == "__main__":
    unittest.main()
