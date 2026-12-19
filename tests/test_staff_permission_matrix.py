"""Tests for the Staff Workspace role-to-permission matrix."""

import ast
import unittest
from pathlib import Path


class StaffPermissionMatrixTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        app_path = Path(__file__).resolve().parents[1] / "app.py"
        tree = ast.parse(app_path.read_text(encoding="utf-8"))
        assignment = next(
            node for node in tree.body
            if isinstance(node, ast.Assign)
            and any(
                isinstance(target, ast.Name) and target.id == "STAFF_ROLES"
                for target in node.targets
            )
        )
        cls.roles = ast.literal_eval(assignment.value)
        cls.function = next(
            node for node in tree.body
            if isinstance(node, ast.FunctionDef)
            and node.name == "staff_has_permission"
        )
        cls.app_path = app_path

    def permission_check(self, role):
        namespace = {
            "STAFF_ROLES": self.roles,
            "get_staff_role": lambda user_id: role,
        }
        module = ast.Module(body=[self.function], type_ignores=[])
        ast.fix_missing_locations(module)
        exec(compile(module, str(self.app_path), "exec"), namespace)
        return namespace["staff_has_permission"]

    def test_admin_has_staff_task_and_project_management(self):
        expected = {
            "view_staff", "manage_staff", "view_tasks", "create_tasks",
            "update_tasks", "view_projects", "manage_projects",
        }
        self.assertEqual(set(self.roles["Admin"]), expected)

    def test_researcher_has_read_project_and_task_permissions_only(self):
        self.assertEqual(
            set(self.roles["Researcher"]),
            {"view_tasks", "update_tasks", "view_projects"},
        )

    def test_moderator_and_support_staff_have_no_project_access(self):
        for role in ("Moderator", "Support Staff"):
            with self.subTest(role=role):
                self.assertEqual(
                    set(self.roles[role]),
                    {"view_tasks", "update_tasks"},
                )

    def test_unknown_role_fails_closed(self):
        check = self.permission_check("Unrecognized")
        self.assertFalse(check("user-1", "view_tasks"))
        self.assertFalse(check("user-1", "manage_projects"))

    def test_missing_active_role_fails_closed(self):
        check = self.permission_check(None)
        self.assertFalse(check("user-1", "view_tasks"))

    def test_permission_check_uses_database_derived_role(self):
        calls = []
        namespace = {
            "STAFF_ROLES": self.roles,
            "get_staff_role": lambda user_id: (
                calls.append(user_id) or "Researcher"
            ),
        }
        module = ast.Module(body=[self.function], type_ignores=[])
        ast.fix_missing_locations(module)
        exec(compile(module, str(self.app_path), "exec"), namespace)
        self.assertTrue(namespace["staff_has_permission"]("user-9", "view_projects"))
        self.assertEqual(calls, ["user-9"])


if __name__ == "__main__":
    unittest.main()
