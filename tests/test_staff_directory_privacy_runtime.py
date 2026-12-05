"""Runtime privacy tests for the Staff directory helper.

The production function is extracted from app.py and executed with database
spies. These tests ensure directory reads are identity- and permission-gated
and expose only the minimum staff metadata.
"""
import ast
import unittest
from pathlib import Path
from types import SimpleNamespace


ROOT = Path(__file__).resolve().parents[1]
APP_SOURCE = (ROOT / "app.py").read_text(encoding="utf-8")


def extract_staff_directory():
    tree = ast.parse(APP_SOURCE, filename="app.py")
    function = next(
        (
            node for node in tree.body
            if isinstance(node, ast.FunctionDef)
            and node.name == "get_staff_directory"
        ),
        None,
    )
    if function is None:
        raise AssertionError("Missing production function: get_staff_directory")
    module = ast.Module(body=[function], type_ignores=[])
    ast.fix_missing_locations(module)
    return compile(module, "app.py", "exec")


class StaffDirectoryPrivacyRuntimeTests(unittest.TestCase):
    def setUp(self):
        self.reads = []
        self.initializations = []
        self.session = SimpleNamespace(
            session_state={"user": {"id": "staff-A"}}
        )
        self.allowed = True

        def fetch_all(query, values=()):
            self.reads.append((query, values))
            return [{"id": 3, "role": "Researcher", "status": "active",
                     "created_at": "2026-01-01"}]

        self.namespace = {
            "st": self.session,
            "staff_has_permission": lambda user_id, permission: (
                self.allowed and user_id == "staff-A" and permission == "view_staff"
            ),
            "initialize_staff_tables": lambda: self.initializations.append(True),
            "db_fetch_all": fetch_all,
        }
        exec(extract_staff_directory(), self.namespace)

    def test_invalid_user_id_is_rejected_before_database_access(self):
        for user_id in (None, "", "   ", 7):
            with self.subTest(user_id=user_id):
                self.assertEqual(self.namespace["get_staff_directory"](user_id), [])
        self.assertEqual(self.reads, [])
        self.assertEqual(self.initializations, [])

    def test_directory_cannot_be_read_for_another_account(self):
        self.assertEqual(self.namespace["get_staff_directory"]("staff-B"), [])
        self.assertEqual(self.reads, [])
        self.assertEqual(self.initializations, [])

    def test_directory_requires_view_staff_permission_before_database_access(self):
        self.allowed = False
        self.assertEqual(self.namespace["get_staff_directory"]("staff-A"), [])
        self.assertEqual(self.reads, [])
        self.assertEqual(self.initializations, [])

    def test_directory_returns_minimal_staff_metadata_only(self):
        result = self.namespace["get_staff_directory"]("staff-A")
        self.assertEqual(len(result), 1)
        self.assertEqual(len(self.reads), 1)
        query, values = self.reads[0]
        normalized = " ".join(query.lower().split())
        self.assertIn("select id, role, status, created_at", normalized)
        self.assertIn("from staff_members", normalized)
        self.assertNotIn("join users", normalized)
        self.assertNotIn("users.email", normalized)
        for private_field in (
            "journal_entries", "journal_vault", "encrypted_content",
            "private_vault_lockouts", "healing_reflections", "ai_messages",
        ):
            self.assertNotIn(private_field, normalized)
        self.assertEqual(values, ())
        self.assertEqual(self.initializations, [True])


if __name__ == "__main__":
    unittest.main()
