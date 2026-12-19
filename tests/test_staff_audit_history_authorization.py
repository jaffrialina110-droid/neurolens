"""Authorization and filtering tests for Staff Workspace audit readers."""

import ast
import unittest
from pathlib import Path


class SessionStub:
    def __init__(self, state):
        self.session_state = state


class StaffAuditHistoryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        app_path = Path(__file__).resolve().parents[1] / "app.py"
        tree = ast.parse(app_path.read_text(encoding="utf-8"))
        wanted = {
            "get_staff_audit_history",
            "get_staff_research_project_audit_history",
        }
        cls.functions = {
            node.name: node for node in tree.body
            if isinstance(node, ast.FunctionDef) and node.name in wanted
        }
        cls.app_path = app_path

    def build(self, name, *, authenticated=True, session_id="admin-1",
              permitted=True, rows=None):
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
        module = ast.Module(body=[self.functions[name]], type_ignores=[])
        ast.fix_missing_locations(module)
        exec(compile(module, str(self.app_path), "exec"), namespace)
        return namespace[name], calls

    def test_general_history_rejects_unauthenticated_actor(self):
        function, calls = self.build(
            "get_staff_audit_history", authenticated=False
        )
        self.assertEqual(function("admin-1"), [])
        self.assertEqual(calls, [])

    def test_general_history_rejects_identity_mismatch(self):
        function, calls = self.build(
            "get_staff_audit_history", session_id="other"
        )
        self.assertEqual(function("admin-1"), [])
        self.assertEqual(calls, [])

    def test_general_history_requires_management_permission(self):
        function, calls = self.build(
            "get_staff_audit_history", permitted=False
        )
        self.assertEqual(function("admin-1"), [])
        self.assertEqual(calls, [
            ("permission", "admin-1", "manage_projects")
        ])

    def test_general_history_filters_to_allowlisted_staff_events(self):
        expected = [{"action": "staff_task_created"}]
        function, calls = self.build(
            "get_staff_audit_history", rows=expected
        )
        self.assertEqual(function("admin-1"), expected)
        self.assertEqual(calls[0], (
            "permission", "admin-1", "manage_projects"
        ))
        query, params = calls[1][1], calls[1][2]
        for event in (
            "staff_member_role_assigned",
            "staff_task_created",
            "staff_task_status_updated",
            "staff_research_project_created",
            "staff_research_project_updated",
        ):
            self.assertIn(event, query)
        self.assertIn("ORDER BY created_at DESC", query)
        self.assertEqual(params, (50,))

    def test_history_limit_is_clamped_and_invalid_values_default(self):
        function, calls = self.build("get_staff_audit_history")
        function("admin-1", 500)
        function("admin-1", 0)
        function("admin-1", "invalid")
        self.assertEqual(
            [call[2] for call in calls if call[0] == "fetch"],
            [(100,), (1,), (50,)]
        )

    def test_project_history_only_returns_project_events(self):
        expected = [{"action": "staff_research_project_updated"}]
        function, calls = self.build(
            "get_staff_research_project_audit_history", rows=expected
        )
        self.assertEqual(function("admin-1", 20), expected)
        query, params = calls[1][1], calls[1][2]
        self.assertIn("staff_research_project_created", query)
        self.assertIn("staff_research_project_updated", query)
        self.assertNotIn("staff_task_created", query)
        self.assertEqual(params, (20,))

    def test_project_history_requires_permission_and_matching_identity(self):
        denied, calls = self.build(
            "get_staff_research_project_audit_history", permitted=False
        )
        self.assertEqual(denied("admin-1"), [])
        self.assertEqual(len(calls), 1)

        mismatch, mismatch_calls = self.build(
            "get_staff_research_project_audit_history",
            session_id="other"
        )
        self.assertEqual(mismatch("admin-1"), [])
        self.assertEqual(mismatch_calls, [])


if __name__ == "__main__":
    unittest.main()
