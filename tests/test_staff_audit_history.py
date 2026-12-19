"""Functional authorization tests for staff activity audit history."""

import ast
import unittest
from pathlib import Path


class StreamlitStub:
    def __init__(self, state):
        self.session_state = state


class StaffAuditHistoryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        app_path = Path(__file__).resolve().parents[1] / "app.py"
        tree = ast.parse(app_path.read_text(encoding="utf-8"))
        function = next(
            node for node in tree.body
            if isinstance(node, ast.FunctionDef)
            and node.name == "get_staff_audit_history"
        )
        module = ast.Module(body=[function], type_ignores=[])
        ast.fix_missing_locations(module)
        cls.module = module
        cls.app_path = app_path

    def make_function(self, state, permission=True, rows=None):
        calls = []

        def staff_has_permission(user_id, permission_name):
            calls.append(("permission", user_id, permission_name))
            return permission

        def db_fetch_all(query, values):
            calls.append(("query", query, values))
            return rows or []

        namespace = dict(self.namespace)
        namespace.update({
            "st": StreamlitStub(state),
            "staff_has_permission": staff_has_permission,
            "db_fetch_all": db_fetch_all,
        })
        exec(compile(self.module, str(self.app_path), "exec"), namespace)
        return namespace["get_staff_audit_history"], calls

    def test_admin_sees_allowlisted_staff_events_with_bounded_limit(self):
        state = {
            "authenticated": True,
            "user": {"id": "admin-1"},
        }
        rows = [{"user_id": "admin-1", "action": "staff_task_created"}]
        function, calls = self.make_function(state, rows=rows)

        result = function("admin-1", 500)

        self.assertEqual(result, rows)
        self.assertEqual(calls[0], ("permission", "admin-1", "manage_projects"))
        query_call = calls[1]
        self.assertEqual(query_call[2], (100,))
        for action in (
            "staff_member_role_assigned",
            "staff_task_created",
            "staff_task_status_updated",
            "staff_research_project_created",
            "staff_research_project_updated",
        ):
            self.assertIn(action, query_call[1])

    def test_unauthenticated_user_cannot_read_staff_audit(self):
        function, calls = self.make_function({
            "authenticated": False,
            "user": {"id": "admin-1"},
        })

        self.assertEqual(function("admin-1"), [])
        self.assertEqual(calls, [])

    def test_mismatched_session_identity_cannot_read_staff_audit(self):
        function, calls = self.make_function({
            "authenticated": True,
            "user": {"id": "someone-else"},
        })

        self.assertEqual(function("admin-1"), [])
        self.assertEqual(calls, [])

    def test_non_admin_cannot_read_staff_audit(self):
        function, calls = self.make_function({
            "authenticated": True,
            "user": {"id": "staff-1"},
        }, permission=False)

        self.assertEqual(function("staff-1"), [])
        self.assertEqual(calls, [
            ("permission", "staff-1", "manage_projects")
        ])

    def test_invalid_limit_uses_safe_default(self):
        function, calls = self.make_function({
            "authenticated": True,
            "user": {"id": "admin-1"},
        })

        function("admin-1", "invalid")

        self.assertEqual(calls[1][2], (50,))


if __name__ == "__main__":
    unittest.main()
