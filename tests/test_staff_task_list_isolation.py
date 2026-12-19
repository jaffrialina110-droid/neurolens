"""Functional task-list isolation tests for Staff Workspace roles."""

import ast
import unittest
from pathlib import Path


class SessionStub:
    def __init__(self, state):
        self.session_state = state


class StaffTaskListIsolationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        app_path = Path(__file__).resolve().parents[1] / "app.py"
        tree = ast.parse(app_path.read_text(encoding="utf-8"))
        cls.function = next(
            node for node in tree.body
            if isinstance(node, ast.FunctionDef)
            and node.name == "get_staff_tasks"
        )
        cls.app_path = app_path

    def build(self, *, authenticated=True, session_id="staff-1",
              role="Researcher", rows=None):
        calls = []
        namespace = {
            "st": SessionStub({
                "authenticated": authenticated,
                "user": {"id": session_id},
            }),
            "initialize_staff_tables": lambda: calls.append(("initialize",)),
            "get_staff_role": lambda user_id: (
                calls.append(("role", user_id)) or role
            ),
            "staff_has_permission": lambda user_id, permission: (
                calls.append(("permission", user_id, permission)) or True
            ),
            "db_fetch_all": lambda query, params=(): (
                calls.append(("fetch", query, params)) or (rows or [])
            ),
        }
        module = ast.Module(body=[self.function], type_ignores=[])
        ast.fix_missing_locations(module)
        exec(compile(module, str(self.app_path), "exec"), namespace)
        return namespace["get_staff_tasks"], calls

    def test_rejects_unauthenticated_and_mismatched_identity(self):
        for kwargs in (
            {"authenticated": False},
            {"session_id": "different-user"},
        ):
            function, calls = self.build(**kwargs)
            self.assertEqual(function("staff-1"), [])
            self.assertEqual(calls, [])

    def test_missing_active_role_returns_no_tasks(self):
        function, calls = self.build(role=None)
        self.assertEqual(function("staff-1"), [])
        self.assertEqual(
            [item[0] for item in calls], ["initialize", "role"]
        )

    def test_researcher_query_is_scoped_to_assigned_user(self):
        expected = [{"id": 3, "assigned_to": "staff-1"}]
        function, calls = self.build(role="Researcher", rows=expected)
        # A caller-supplied Admin role must not override the DB-derived role.
        self.assertEqual(function("staff-1", role="Admin"), expected)
        self.assertEqual(calls[-1][2], ("staff-1",))
        self.assertIn("WHERE assigned_to = ?", calls[-1][1])
        self.assertIn(("permission", "staff-1", "view_tasks"), calls)

    def test_user_without_view_permission_gets_no_tasks(self):
        function, calls = self.build(role="Researcher")
        # Replace the permission stub with a deny decision.
        namespace = {
            "st": SessionStub({
                "authenticated": True,
                "user": {"id": "staff-1"},
            }),
            "initialize_staff_tables": lambda: calls.append(("initialize",)),
            "get_staff_role": lambda user_id: (
                calls.append(("role", user_id)) or "Researcher"
            ),
            "staff_has_permission": lambda user_id, permission: (
                calls.append(("permission", user_id, permission)) or False
            ),
            "db_fetch_all": lambda query, params=(): (
                calls.append(("fetch", query, params)) or []
            ),
        }
        module = ast.Module(body=[self.function], type_ignores=[])
        ast.fix_missing_locations(module)
        exec(compile(module, str(self.app_path), "exec"), namespace)
        self.assertEqual(namespace["get_staff_tasks"]("staff-1"), [])
        self.assertEqual(calls[-1], ("permission", "staff-1", "view_tasks"))
        self.assertFalse(any(item[0] == "fetch" for item in calls))

    def test_admin_can_fetch_workspace_task_list(self):
        expected = [{"id": 3, "assigned_to": "staff-2"}]
        function, calls = self.build(role="Admin", rows=expected)
        self.assertEqual(function("staff-1", role="Researcher"), expected)
        self.assertEqual(calls[-1][2], ())
        self.assertIn("LEFT JOIN users", calls[-1][1])
        self.assertNotIn("WHERE assigned_to = ?", calls[-1][1])
        self.assertIn(("permission", "staff-1", "view_tasks"), calls)


if __name__ == "__main__":
    unittest.main()
