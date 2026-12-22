"""Functional authorization tests for staff task status updates."""

import ast
import unittest
from datetime import datetime
from pathlib import Path


class SessionStub:
    def __init__(self, state):
        self.session_state = state


class StaffTaskUpdateTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        app_path = Path(__file__).resolve().parents[1] / "app.py"
        tree = ast.parse(app_path.read_text(encoding="utf-8"))
        cls.function = next(
            node for node in tree.body
            if isinstance(node, ast.FunctionDef)
            and node.name == "update_staff_task"
        )
        cls.app_path = app_path

    def build(self, *, authenticated=True, session_id="staff-1",
              role="Researcher", permitted=True, write_result=True):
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
                calls.append(("permission", user_id, permission)) or permitted
            ),
            "_execute_staff_change_with_audit": lambda *args: (
                calls.append(("write", args)) or write_result
            ),
            "datetime": datetime,
        }
        module = ast.Module(body=[self.function], type_ignores=[])
        ast.fix_missing_locations(module)
        exec(compile(module, str(self.app_path), "exec"), namespace)
        return namespace["update_staff_task"], calls

    def test_rejects_unauthenticated_actor_before_database_work(self):
        function, calls = self.build(authenticated=False)

        self.assertFalse(function(10, "Completed", "staff-1"))
        self.assertEqual(calls, [])

    def test_rejects_session_identity_mismatch(self):
        function, calls = self.build(session_id="someone-else")

        self.assertFalse(function(10, "Completed", "staff-1"))
        self.assertEqual(calls, [])

    def test_rejects_invalid_status(self):
        function, calls = self.build()

        self.assertFalse(function(10, "Unknown", "staff-1"))
        self.assertEqual(calls, [])

    def test_rejects_user_without_update_permission(self):
        function, calls = self.build(permitted=False)

        self.assertFalse(function(10, "Completed", "staff-1"))
        self.assertEqual(
            [call[0] for call in calls],
            ["initialize", "role", "permission"],
        )

    def test_valid_update_uses_atomic_audit_helper(self):
        function, calls = self.build()

        self.assertTrue(function(10, "Completed", "staff-1"))
        self.assertEqual(
            [call[0] for call in calls],
            ["initialize", "role", "permission", "write"],
        )
        args = calls[-1][1]
        self.assertEqual(args[2], "staff-1")
        self.assertEqual(args[3], "staff_task_status_updated")
        self.assertIn("assigned_to = ?", args[0])
        self.assertIn("staff_members.role = ?", args[4])
        self.assertEqual(args[5], ("staff-1", "Researcher"))

    def test_admin_update_uses_admin_scoped_query(self):
        function, calls = self.build(role="Admin")

        self.assertTrue(function(10, "Completed", "staff-1"))
        args = calls[-1][1]
        self.assertNotIn("assigned_to = ?", args[0])
        self.assertIn("staff_members.role = ?", args[4])
        self.assertEqual(args[5], ("staff-1", "Admin"))

    def test_reports_atomic_write_failure(self):
        function, calls = self.build(write_result=False)

        self.assertFalse(function(10, "Completed", "staff-1"))
        self.assertEqual(calls[-1][0], "write")


if __name__ == "__main__":
    unittest.main()
