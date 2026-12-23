"""Regression tests for staff-directory task assignee identifiers."""

import ast
import unittest
from pathlib import Path


class StaffDirectoryIdentifierTests(unittest.TestCase):
    def test_directory_exposes_user_id_not_staff_row_id(self):
        app_path = Path(__file__).resolve().parents[1] / "app.py"
        tree = ast.parse(app_path.read_text(encoding="utf-8"))
        function = next(
            node for node in tree.body
            if isinstance(node, ast.FunctionDef)
            and node.name == "get_active_staff_directory"
        )
        module = ast.Module(body=[function], type_ignores=[])
        ast.fix_missing_locations(module)
        calls = []
        namespace = {
            "st": type("Session", (), {
                "session_state": {
                    "authenticated": True,
                    "user": {"id": 100},
                }
            })(),
            "staff_has_permission": lambda user_id, permission: (
                user_id == 100 and permission == "view_staff"
            ),
            "db_fetch_all": lambda query: calls.append(query) or [],
        }
        exec(compile(module, str(app_path), "exec"), namespace)

        self.assertEqual(namespace["get_active_staff_directory"](100), [])
        self.assertEqual(len(calls), 1)
        query = calls[0]
        self.assertIn("staff_members.user_id AS id", query)
        self.assertNotIn("SELECT staff_members.id,", query)
        self.assertIn("users.id = staff_members.user_id", query)


if __name__ == "__main__":
    unittest.main()
