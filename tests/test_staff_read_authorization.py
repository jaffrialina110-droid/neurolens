"""Functional authorization tests for Staff Workspace read endpoints."""

import ast
import unittest
from pathlib import Path


class SessionStub:
    def __init__(self, state):
        self.session_state = state


class StaffReadAuthorizationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        app_path = Path(__file__).resolve().parents[1] / "app.py"
        tree = ast.parse(app_path.read_text(encoding="utf-8"))
        wanted = {"get_active_staff_directory", "get_staff_research_projects"}
        cls.functions = {
            node.name: node for node in tree.body
            if isinstance(node, ast.FunctionDef) and node.name in wanted
        }
        cls.app_path = app_path

    def build(self, function_name, *, authenticated=True,
              session_id="admin-1", permitted=True, rows=None):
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
            "db_fetch_all": lambda query, params=(): (
                calls.append(("fetch", query, params)) or (rows or [])
            ),
        }
        module = ast.Module(
            body=[self.functions[function_name]], type_ignores=[]
        )
        ast.fix_missing_locations(module)
        exec(compile(module, str(self.app_path), "exec"), namespace)
        return namespace[function_name], calls

    def test_directory_rejects_unauthenticated_session(self):
        function, calls = self.build(
            "get_active_staff_directory", authenticated=False
        )
        self.assertEqual(function("admin-1"), [])
        self.assertEqual(calls, [])

    def test_directory_rejects_identity_mismatch(self):
        function, calls = self.build(
            "get_active_staff_directory", session_id="other"
        )
        self.assertEqual(function("admin-1"), [])
        self.assertEqual(calls, [])

    def test_directory_requires_view_staff_permission(self):
        function, calls = self.build(
            "get_active_staff_directory", permitted=False
        )
        self.assertEqual(function("admin-1"), [])
        self.assertEqual(
            [item[0] for item in calls], ["permission"]
        )
        self.assertEqual(calls[0][2], "view_staff")

    def test_directory_returns_only_active_joined_records(self):
        expected = [{"id": 1, "email": "staff@example.test"}]
        function, calls = self.build(
            "get_active_staff_directory", rows=expected
        )
        self.assertEqual(function("admin-1"), expected)
        self.assertEqual([item[0] for item in calls], ["permission", "fetch"])
        sql = calls[-1][1]
        self.assertIn("staff_members.status = 'active'", sql)
        self.assertIn("users.active = 1", sql)

    def test_projects_reject_identity_mismatch(self):
        function, calls = self.build(
            "get_staff_research_projects", session_id="different"
        )
        self.assertEqual(function("admin-1"), [])
        self.assertEqual(calls, [])

    def test_projects_require_view_projects_permission(self):
        function, calls = self.build(
            "get_staff_research_projects", permitted=False
        )
        self.assertEqual(function("admin-1"), [])
        self.assertEqual(calls[0][2], "view_projects")
        self.assertEqual(len(calls), 1)

    def test_projects_return_rows_after_authorization(self):
        expected = [{"id": 7, "title": "Cognition study"}]
        function, calls = self.build(
            "get_staff_research_projects", rows=expected
        )
        self.assertEqual(function("admin-1"), expected)
        self.assertEqual([item[0] for item in calls], ["permission", "fetch"])
        self.assertIn("FROM research_projects", calls[-1][1])


if __name__ == "__main__":
    unittest.main()
