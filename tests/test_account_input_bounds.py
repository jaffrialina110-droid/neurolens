"""Regression tests for bounded account identity and password inputs."""

import ast
import re
import unittest
from pathlib import Path


class AccountInputBoundsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        source = Path(__file__).resolve().parents[1] / "app.py"
        tree = ast.parse(source.read_text(encoding="utf-8"))
        cls.functions = {
            node.name: node for node in tree.body
            if isinstance(node, ast.FunctionDef)
        }
        cls.source = source

    def _load(self, names, namespace):
        module = ast.Module(
            body=[self.functions[name] for name in names],
            type_ignores=[],
        )
        ast.fix_missing_locations(module)
        exec(compile(module, str(self.source), "exec"), namespace)
        return namespace

    def test_email_length_is_bounded(self):
        ns = self._load(["valid_email"], {"re": re})
        valid = ns["valid_email"]
        self.assertTrue(valid("a" * 240 + "@x.com"))
        self.assertFalse(valid("a" * 249 + "@x.com"))
        self.assertFalse(valid(None))

    def test_password_length_is_bounded(self):
        ns = self._load(["valid_password"], {})
        valid = ns["valid_password"]
        self.assertTrue(valid("SecurePass123"))
        self.assertTrue(valid("A" + "a" * 120 + "1"))
        self.assertFalse(valid("A" + "a" * 127 + "1"))
        self.assertFalse(valid("short"))
        self.assertFalse(valid(None))

    def test_registration_rejects_non_string_fields_before_hashing_or_database_access(self):
        calls = []
        namespace = {
            "valid_email": lambda value: calls.append(("email", value)) or True,
            "valid_password": lambda value: calls.append(("password", value)) or True,
            "secrets": type("Secrets", (), {"token_hex": staticmethod(lambda n: "unused")}),
            "hash_secret": lambda value: calls.append(("hash", value)),
            "get_local_db": lambda: calls.append(("db", None)),
        }
        ns = self._load(["register_user"], namespace)
        register = ns["register_user"]

        self.assertFalse(register(None, "a@example.com", "SecurePass123", "Ayna Jaffri")[0])
        self.assertFalse(register("valid_user", None, "SecurePass123", "Ayna Jaffri")[0])
        self.assertFalse(register("valid_user", "a@example.com", "SecurePass123", None)[0])
        self.assertEqual(calls, [])

    def test_registration_rejects_oversized_fields_before_hashing_or_database_access(self):
        calls = []
        namespace = {
            "valid_email": lambda value: isinstance(value, str) and len(value) <= 254,
            "valid_password": lambda value: isinstance(value, str) and 10 <= len(value) <= 128,
            "secrets": type("Secrets", (), {"token_hex": staticmethod(lambda n: "unused")}),
            "hash_secret": lambda value: calls.append(("hash", value)),
            "get_local_db": lambda: calls.append(("db", None)),
        }
        ns = self._load(["register_user"], namespace)
        register = ns["register_user"]

        self.assertFalse(register("u" * 33, "a@example.com", "SecurePass123", "Ayna Jaffri")[0])
        self.assertFalse(register("valid_user", "a" * 249 + "@x.com", "SecurePass123", "Ayna Jaffri")[0])
        self.assertFalse(register("valid_user", "a@example.com", "SecurePass123", "A" * 81)[0])
        self.assertFalse(register("valid_user", "a@example.com", "A" + "a" * 127 + "1", "Ayna Jaffri")[0])
        self.assertEqual(calls, [])


if __name__ == "__main__":
    unittest.main()
