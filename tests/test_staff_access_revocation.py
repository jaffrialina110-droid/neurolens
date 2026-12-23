"""Tests that inactive staff records and disabled accounts lose access."""

import ast
import unittest
from pathlib import Path


class StaffAccessRevocationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        app_path = Path(__file__).resolve().parents[1] / "app.py"
        tree = ast.parse(app_path.read_text(encoding="utf-8"))
        names = {"get_staff_record", "get_staff_role", "staff_has_permission"}
        functions = [
            node for node in tree.body
            if isinstance(node, ast.FunctionDef) and node.name in names
        ]
        module = ast.Module(body=functions, type_ignores=[])
        ast.fix_missing_locations(module)
        cls.namespace = {
            "initialize_staff_tables": lambda: None,
            "db_fetch_one": lambda query, values: None,
            "STAFF_ROLES": {
                "Admin": ["view_staff", "view_tasks"],
                "Researcher": ["view_tasks"],
                "Moderator": ["view_tasks"],
            },
        }
        exec(compile(module, str(app_path), "exec"), cls.namespace)

    def test_staff_lookup_requires_active_staff_and_active_user(self):
        calls = []
        self.namespace["db_fetch_one"] = (
            lambda query, values: calls.append((query, values)) or None
        )
        record = self.namespace["get_staff_record"]("staff-1")
        self.assertIsNone(record)
        query, values = calls[0]
        self.assertEqual(values, ("staff-1",))
        self.assertIn("staff_members.status = 'active'", query)
        self.assertIn("users.active = 1", query)

    def test_inactive_staff_record_has_no_role_or_permissions(self):
        self.namespace["db_fetch_one"] = lambda query, values: None
        self.assertIsNone(self.namespace["get_staff_role"]("staff-1"))
        self.assertFalse(
            self.namespace["staff_has_permission"]("staff-1", "view_tasks")
        )

    def test_active_role_receives_only_declared_permissions(self):
        self.namespace["db_fetch_one"] = (
            lambda query, values: {"role": "Researcher"}
        )
        self.assertEqual(self.namespace["get_staff_role"]("staff-1"), "Researcher")
        self.assertTrue(
            self.namespace["staff_has_permission"]("staff-1", "view_tasks")
        )
        self.assertFalse(
            self.namespace["staff_has_permission"]("staff-1", "manage_staff")
        )

    def test_permission_is_revoked_on_next_check_after_staff_deactivation(self):
        active_record = {"role": "Researcher"}
        lookups = []

        def fetch_staff_record(query, values):
            lookups.append((query, values))
            return active_record.copy() if active_record else None

        self.namespace["db_fetch_one"] = fetch_staff_record

        self.assertTrue(
            self.namespace["staff_has_permission"]("staff-1", "view_tasks")
        )
        # Simulate an owner deactivating the staff record in the database.
        active_record.clear()
        self.assertFalse(
            self.namespace["staff_has_permission"]("staff-1", "view_tasks")
        )
        self.assertEqual(len(lookups), 2)
        self.assertTrue(all(values == ("staff-1",) for _, values in lookups))

    def test_unknown_role_fails_closed(self):
        self.namespace["db_fetch_one"] = (
            lambda query, values: {"role": "Unknown"}
        )
        self.assertFalse(
            self.namespace["staff_has_permission"]("staff-1", "view_tasks")
        )


if __name__ == "__main__":
    unittest.main()
