"""Authorization tests for owner-controlled staff deactivation."""

import ast
import unittest
from pathlib import Path


class SessionStub:
    def __init__(self, state):
        self.session_state = state


class StaffDeactivationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        app_path = Path(__file__).resolve().parents[1] / "app.py"
        tree = ast.parse(app_path.read_text(encoding="utf-8"))
        wanted = {"deactivate_staff_member"}
        cls.functions = [
            node for node in tree.body
            if isinstance(node, ast.FunctionDef) and node.name in wanted
        ]
        module = ast.Module(body=cls.functions, type_ignores=[])
        ast.fix_missing_locations(module)
        cls.app_path = app_path
        cls.namespace = {}

    def build(self, *, authenticated=True, session_id="owner-1",
              is_owner=True, target=True):
        calls = []
        namespace = {
            "st": SessionStub({
                "authenticated": authenticated,
                "user": {"id": session_id},
            }),
            "is_neurolens_owner": lambda: is_owner,
            "initialize_staff_tables": lambda: calls.append("initialized"),
            "_execute_staff_change_with_audit": lambda *args: (
                calls.append(("transaction", args)) or target
            ),
        }
        module = ast.Module(body=self.functions, type_ignores=[])
        ast.fix_missing_locations(module)
        exec(compile(module, str(self.app_path), "exec"), namespace)
        return namespace["deactivate_staff_member"], calls

    def test_owner_deactivation_uses_atomic_audit_transaction(self):
        function, calls = self.build()
        self.assertTrue(function("staff-1", actor_user_id="owner-1"))
        transaction = next(
            call for call in calls
            if isinstance(call, tuple) and call[0] == "transaction"
        )
        self.assertIn("SET status = 'inactive'", transaction[1][0])
        self.assertEqual(transaction[1][1], ("staff-1",))
        self.assertEqual(
            transaction[1][2:],
            ("owner-1", "staff_member_deactivated",
             transaction[1][4], ("staff-1",)),
        )
        self.assertIn("users.active = 1", transaction[1][4])

    def test_non_owner_cannot_deactivate_staff(self):
        function, calls = self.build(is_owner=False)
        self.assertFalse(function("staff-1", actor_user_id="owner-1"))
        self.assertEqual(calls, [])

    def test_unauthenticated_actor_is_rejected(self):
        function, calls = self.build(authenticated=False)
        self.assertFalse(function("staff-1", actor_user_id="owner-1"))
        self.assertEqual(calls, [])

    def test_actor_must_match_session_identity(self):
        function, calls = self.build(session_id="other-user")
        self.assertFalse(function("staff-1", actor_user_id="owner-1"))
        self.assertEqual(calls, [])

    def test_missing_or_inactive_staff_is_rejected(self):
        function, calls = self.build(target=False)
        self.assertFalse(function("staff-1", actor_user_id="owner-1"))
        self.assertIn("initialized", calls)
        transaction = next(
            call for call in calls
            if isinstance(call, tuple) and call[0] == "transaction"
        )
        self.assertIn("users.active = 1", transaction[1][4])
        self.assertEqual(transaction[1][5], ("staff-1",))

    def test_owner_cannot_deactivate_own_account(self):
        function, calls = self.build()
        self.assertFalse(function("owner-1", actor_user_id="owner-1"))
        self.assertEqual(calls, [])


if __name__ == "__main__":
    unittest.main()
