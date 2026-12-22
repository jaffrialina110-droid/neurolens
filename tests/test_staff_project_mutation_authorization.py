"""Functional authorization tests for staff research project changes."""

import ast
import unittest
from datetime import datetime
from pathlib import Path


class SessionStub:
    def __init__(self, state):
        self.session_state = state


class StaffProjectMutationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        app_path = Path(__file__).resolve().parents[1] / "app.py"
        tree = ast.parse(app_path.read_text(encoding="utf-8"))
        wanted = {
            "create_staff_research_project",
            "update_staff_research_project",
        }
        cls.functions = {
            node.name: node for node in tree.body
            if isinstance(node, ast.FunctionDef) and node.name in wanted
        }
        cls.app_path = app_path

    def build(self, name, *, authenticated=True, session_id="admin-1",
              permitted=True, write_result=True):
        calls = []
        namespace = {
            "st": SessionStub({
                "authenticated": authenticated,
                "user": {"id": session_id},
            }),
            "staff_has_permission": lambda user_id, permission: (
                calls.append(("permission", user_id, permission))
                or permitted
            ),
            "initialize_staff_tables": lambda: calls.append(("initialize",)),
            "_execute_staff_change_with_audit": lambda *args: (
                calls.append(("write", args)) or write_result
            ),
            "datetime": datetime,
        }
        module = ast.Module(body=[self.functions[name]], type_ignores=[])
        ast.fix_missing_locations(module)
        exec(compile(module, str(self.app_path), "exec"), namespace)
        return namespace[name], calls

    def test_create_rejects_unauthenticated_or_mismatched_actor(self):
        for kwargs in (
            {"authenticated": False},
            {"session_id": "different"},
        ):
            function, calls = self.build(
                "create_staff_research_project", **kwargs
            )
            self.assertFalse(
                function("Cognition", "Study", "Planning", "admin-1")
            )
            self.assertEqual(calls, [])

    def test_create_requires_manage_projects(self):
        function, calls = self.build(
            "create_staff_research_project", permitted=False
        )
        self.assertFalse(
            function("Cognition", "Study", "Planning", "admin-1")
        )
        self.assertEqual(calls, [("permission", "admin-1", "manage_projects")])

    def test_create_validates_title_and_status_before_write(self):
        function, calls = self.build("create_staff_research_project")
        self.assertFalse(function(" ", "Study", "Planning", "admin-1"))
        self.assertFalse(
            function("Cognition", "Study", "Unknown", "admin-1")
        )
        self.assertEqual([item[0] for item in calls], ["permission", "permission"])

    def test_create_uses_atomic_audit_helper(self):
        function, calls = self.build("create_staff_research_project")
        self.assertTrue(
            function("Cognition", "Study", "Planning", "admin-1")
        )
        args = calls[-1][1]
        self.assertEqual(args[2], "admin-1")
        self.assertEqual(args[3], "staff_research_project_created")
        self.assertIn("INSERT INTO research_projects", args[0])
        self.assertIn("staff_members.role = 'Admin'", args[4])
        self.assertEqual(args[5], ("admin-1",))

    def test_update_rejects_identity_and_permission_failures(self):
        for kwargs in (
            {"authenticated": False},
            {"session_id": "different"},
            {"permitted": False},
        ):
            function, calls = self.build(
                "update_staff_research_project", **kwargs
            )
            self.assertFalse(
                function(5, "Cognition", "Study", "Active", "admin-1")
            )
            if kwargs.get("permitted") is False:
                self.assertEqual(calls[0][2], "manage_projects")
            else:
                self.assertEqual(calls, [])

    def test_update_validates_fields_before_write(self):
        function, calls = self.build("update_staff_research_project")
        self.assertFalse(function(5, "", "Study", "Active", "admin-1"))
        self.assertFalse(
            function(5, "Cognition", "Study", "Unknown", "admin-1")
        )
        self.assertFalse(any(item[0] == "write" for item in calls))

    def test_update_uses_atomic_audit_helper(self):
        function, calls = self.build("update_staff_research_project")
        self.assertTrue(
            function(5, "Cognition", "Study", "Active", "admin-1")
        )
        args = calls[-1][1]
        self.assertEqual(args[2], "admin-1")
        self.assertEqual(args[3], "staff_research_project_updated")
        self.assertIn("WHERE id = ?", args[0])
        self.assertIn("staff_members.role = 'Admin'", args[4])
        self.assertEqual(args[5], ("admin-1",))

    def test_update_returns_atomic_write_failure(self):
        function, calls = self.build(
            "update_staff_research_project", write_result=False
        )
        self.assertFalse(
            function(5, "Cognition", "Study", "Active", "admin-1")
        )
        self.assertEqual(calls[-1][0], "write")


if __name__ == "__main__":
    unittest.main()
