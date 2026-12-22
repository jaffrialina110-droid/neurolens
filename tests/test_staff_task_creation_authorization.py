"""Functional authorization tests for staff task creation and assignment."""

import ast
import unittest
from datetime import datetime
from pathlib import Path


class SessionStub:
    def __init__(self, state):
        self.session_state = state


class StaffTaskCreationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        app_path = Path(__file__).resolve().parents[1] / "app.py"
        tree = ast.parse(app_path.read_text(encoding="utf-8"))
        cls.function = next(
            node for node in tree.body
            if isinstance(node, ast.FunctionDef)
            and node.name == "create_staff_task"
        )
        cls.app_path = app_path

    def build(self, *, authenticated=True, session_id="admin-1",
              permitted=True, active_target=True, write_result=True):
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
                calls.append(("write", args)) or (write_result and active_target)
            ),
            "datetime": datetime,
        }
        module = ast.Module(body=[self.function], type_ignores=[])
        ast.fix_missing_locations(module)
        exec(compile(module, str(self.app_path), "exec"), namespace)
        return namespace["create_staff_task"], calls

    def invoke(self, function, *, created_by="admin-1", actor="admin-1",
               title="Review study", description="Read methods",
               category="Research", assigned_to="staff-2"):
        return function(
            title, description, category, assigned_to, created_by, actor
        )

    def test_rejects_unauthenticated_actor(self):
        function, calls = self.build(authenticated=False)
        self.assertFalse(self.invoke(function))
        self.assertEqual(calls, [])

    def test_rejects_session_actor_mismatch(self):
        function, calls = self.build(session_id="other")
        self.assertFalse(self.invoke(function))
        self.assertEqual(calls, [])

    def test_rejects_creator_actor_mismatch(self):
        function, calls = self.build()
        self.assertFalse(self.invoke(function, created_by="other"))
        self.assertEqual(calls, [])

    def test_requires_create_tasks_permission(self):
        function, calls = self.build(permitted=False)
        self.assertFalse(self.invoke(function))
        self.assertEqual(calls, [("permission", "admin-1", "create_tasks")])

    def test_rejects_invalid_task_fields_before_database_write(self):
        function, calls = self.build()
        self.assertFalse(self.invoke(function, title=" "))
        self.assertFalse(self.invoke(function, category=""))
        self.assertFalse(self.invoke(function, title="x" * 121))
        self.assertFalse(self.invoke(function, description="x" * 2001))
        self.assertFalse(self.invoke(function, category="x" * 61))
        self.assertFalse(any(call[0] == "write" for call in calls))

    def test_rejects_inactive_or_missing_assignee(self):
        function, calls = self.build(active_target=False)
        self.assertFalse(self.invoke(function))
        self.assertEqual(
            [call[0] for call in calls],
            ["permission", "initialize", "write"],
        )

    def test_valid_task_is_assigned_and_audited(self):
        function, calls = self.build()
        self.assertTrue(self.invoke(function))
        self.assertEqual(
            [call[0] for call in calls],
            ["permission", "initialize", "write"],
        )
        args = calls[-1][1]
        self.assertEqual(args[2], "admin-1")
        self.assertIn("actor_staff.role = 'Admin'", args[4])
        self.assertIn("target_staff.status = 'active'", args[4])
        self.assertIn("actor_user.active = 1", args[4])
        self.assertEqual(args[5], ("staff-2", "admin-1"))
        self.assertEqual(args[3], "staff_task_created")
        self.assertIn("INSERT INTO staff_tasks", args[0])
        self.assertIn("staff-2", args[1])

    def test_returns_failure_when_atomic_write_fails(self):
        function, calls = self.build(write_result=False)
        self.assertFalse(self.invoke(function))
        self.assertEqual(calls[-1][0], "write")


if __name__ == "__main__":
    unittest.main()
