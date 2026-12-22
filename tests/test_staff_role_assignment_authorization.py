"""Authorization tests for owner-controlled staff role assignment."""

import ast
from datetime import datetime
import unittest
from pathlib import Path


class SessionState(dict):
    pass


class StreamlitStub:
    def __init__(self):
        self.session_state = SessionState(authenticated=True, user={"id": "owner-1"})


class StaffRoleAssignmentAuthorizationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        app_path = Path(__file__).resolve().parents[1] / "app.py"
        tree = ast.parse(app_path.read_text(encoding="utf-8"))
        function = next(
            node for node in tree.body
            if isinstance(node, ast.FunctionDef)
            and node.name == "create_staff_member"
        )
        module = ast.Module(body=[function], type_ignores=[])
        ast.fix_missing_locations(module)
        cls.namespace = {
            "st": StreamlitStub(),
            "STAFF_ROLES": {
                "Admin": ["view_staff"],
                "Researcher": ["view_tasks"],
                "Moderator": ["view_tasks"],
            },
            "datetime": datetime,
            "is_neurolens_owner": lambda: True,
            "initialize_staff_tables": lambda: None,
            "_execute_staff_change_with_audit": lambda *args: True,
        }
        exec(compile(module, str(app_path), "exec"), cls.namespace)
        cls.create_staff_member = cls.namespace["create_staff_member"]

    def setUp(self):
        self.calls = []
        self.namespace = type(self).namespace
        self.namespace["st"].session_state = SessionState(
            authenticated=True, user={"id": "owner-1"}
        )
        self.namespace["is_neurolens_owner"] = lambda: True
        self.namespace["initialize_staff_tables"] = lambda: self.calls.append(
            "initialized"
        )
        self.namespace["_execute_staff_change_with_audit"] = (
            lambda *args: self.calls.append(("transaction", args)) or True
        )

    def test_valid_owner_assignment_uses_atomic_audit_transaction(self):
        result = self.namespace["create_staff_member"](
            "staff-1", "Researcher", actor_user_id="owner-1"
        )
        self.assertTrue(result)
        self.assertIn("initialized", self.calls)
        transaction = next(
            item for item in self.calls
            if isinstance(item, tuple) and item[0] == "transaction"
        )
        self.assertEqual(
            transaction[1][2:4],
            ("owner-1", "staff_member_role_assigned"),
        )
        self.assertIn("active = 1", transaction[1][4])
        )
        self.assertEqual(transaction[1][1][:2], ("staff-1", "Researcher"))

    def test_non_owner_cannot_assign_staff_role(self):
        self.namespace["is_neurolens_owner"] = lambda: False
        result = self.namespace["create_staff_member"](
            "staff-1", "Researcher", actor_user_id="owner-1"
        )
        self.assertFalse(result)
        self.assertEqual(self.calls, [])

    def test_actor_identity_must_match_session_user(self):
        result = self.namespace["create_staff_member"](
            "staff-1", "Researcher", actor_user_id="someone-else"
        )
        self.assertFalse(result)
        self.assertEqual(self.calls, [])

    def test_unknown_role_is_rejected_before_database_access(self):
        result = self.namespace["create_staff_member"](
            "staff-1", "Superuser", actor_user_id="owner-1"
        )
        self.assertFalse(result)
        self.assertEqual(self.calls, [])

    def test_missing_or_inactive_target_is_rejected(self):
        self.namespace["_execute_staff_change_with_audit"] = (
            lambda *args: self.calls.append(("transaction", args)) or False
        )
        result = self.namespace["create_staff_member"](
            "missing-user", "Moderator", actor_user_id="owner-1"
        )
        self.assertFalse(result)
        transaction = next(
            item for item in self.calls
            if isinstance(item, tuple) and item[0] == "transaction"
        )
        self.assertIn("active = 1", transaction[1][4])

    def test_unauthenticated_session_cannot_assign_staff_role(self):
        self.namespace["st"].session_state = SessionState(
            authenticated=False, user={"id": "owner-1"}
        )
        result = self.namespace["create_staff_member"](
            "staff-1", "Researcher", actor_user_id="owner-1"
        )
        self.assertFalse(result)
        self.assertEqual(self.calls, [])


if __name__ == "__main__":
    unittest.main()
