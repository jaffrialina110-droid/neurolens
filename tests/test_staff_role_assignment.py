"""Functional authorization tests for owner-controlled staff role assignment."""

import ast
import unittest
from datetime import datetime
from pathlib import Path


class SessionStub:
    def __init__(self, user):
        self.session_state = {"authenticated": True, "user": user}


class StaffRoleAssignmentTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        app_path = Path(__file__).resolve().parents[1] / "app.py"
        tree = ast.parse(app_path.read_text(encoding="utf-8"))
        cls.function = next(
            node for node in tree.body
            if isinstance(node, ast.FunctionDef)
            and node.name == "create_staff_member"
        )
        cls.app_path = app_path

    def build(self, *, user=None, owner=True, target=True, roles=None, audit=True):
        calls = []
        namespace = {
            "st": SessionStub(user or {"id": "owner-1"}),
            "is_neurolens_owner": lambda: owner,
            "STAFF_ROLES": roles or {"Admin", "Researcher", "Moderator"},
            "initialize_staff_tables": lambda: calls.append(("initialize",)),
            "db_fetch_one": lambda query, params: (
                calls.append(("target", query, params)) or ({"id": params[0]} if target else None)
            ),
            "_execute_staff_change_with_audit": lambda *args: (
                calls.append(("audit", args)) or audit
            ),
            "datetime": datetime,
        }
        module = ast.Module(body=[self.function], type_ignores=[])
        ast.fix_missing_locations(module)
        exec(compile(module, str(self.app_path), "exec"), namespace)
        return namespace["create_staff_member"], calls

    def test_rejects_non_owner_without_database_side_effects(self):
        function, calls = self.build(owner=False)

        self.assertFalse(function("staff-2", "Researcher", "owner-1"))
        self.assertEqual(calls, [])

    def test_rejects_actor_session_mismatch(self):
        function, calls = self.build(user={"id": "other-user"})

        self.assertFalse(function("staff-2", "Researcher", "owner-1"))
        self.assertEqual(calls, [])

    def test_rejects_invalid_role_without_database_side_effects(self):
        function, calls = self.build()

        self.assertFalse(function("staff-2", "Superuser", "owner-1"))
        self.assertEqual(calls, [])

    def test_rejects_inactive_or_missing_target(self):
        function, calls = self.build(target=False)

        self.assertFalse(function("staff-2", "Researcher", "owner-1"))
        self.assertEqual([call[0] for call in calls], ["initialize", "target"])
        self.assertIn("active = 1", calls[-1][1])

    def test_rejects_session_without_authenticated_flag(self):
        function, calls = self.build()
        function.__globals__["st"].session_state.pop("authenticated")

        self.assertFalse(function("staff-2", "Researcher", "owner-1"))
        self.assertEqual(calls, [])

    def test_rejects_session_without_user_identity(self):
        function, calls = self.build()
        function.__globals__["st"].session_state["user"] = None

        self.assertFalse(function("staff-2", "Researcher", "owner-1"))
        self.assertEqual(calls, [])

    def test_valid_role_assignment_uses_atomic_audit_helper(self):
        function, calls = self.build()

        self.assertTrue(function("staff-2", "Researcher", "owner-1"))
        self.assertEqual([call[0] for call in calls], ["initialize", "target", "audit"])
        audit_args = calls[-1][1]
        self.assertEqual(audit_args[2], "owner-1")
        self.assertEqual(audit_args[3], "staff_member_role_assigned")
        self.assertIn("ON CONFLICT(user_id)", audit_args[0])
        self.assertIn("DO UPDATE SET role = excluded.role, status = 'active'", audit_args[0])


    def test_returns_failure_when_atomic_audit_write_fails(self):
        function, calls = self.build(audit=False)

        self.assertFalse(function("staff-2", "Researcher", "owner-1"))
        self.assertEqual([call[0] for call in calls], ["initialize", "target", "audit"])
        self.assertEqual(calls[-1][1][3], "staff_member_role_assigned")


if __name__ == "__main__":
    unittest.main()
