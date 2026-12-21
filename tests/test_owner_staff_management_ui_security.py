"""Structural security checks for the owner staff-management UI."""

import ast
import unittest
from pathlib import Path


class OwnerStaffManagementUISecurityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        app_path = Path(__file__).resolve().parents[1] / "app.py"
        tree = ast.parse(app_path.read_text(encoding="utf-8"))
        cls.page = next(
            node for node in tree.body
            if isinstance(node, ast.FunctionDef)
            and node.name == "page_owner_control_center"
        )

    def test_owner_guard_returns_before_staff_management_queries(self):
        owner_guard_index = None
        staff_query_index = None

        for index, node in enumerate(self.page.body):
            if isinstance(node, ast.If) and isinstance(node.test, ast.UnaryOp):
                call = node.test.operand
                if (
                    isinstance(node.test.op, ast.Not)
                    and isinstance(call, ast.Call)
                    and isinstance(call.func, ast.Name)
                    and call.func.id == "is_neurolens_owner"
                    and any(isinstance(child, ast.Return)
                            for child in node.body)
                ):
                    owner_guard_index = index

            if isinstance(node, ast.With):
                for child in ast.walk(node):
                    if isinstance(child, ast.Call) and isinstance(child.func, ast.Name):
                        if child.func.id == "db_fetch_all":
                            if any(
                                isinstance(arg, ast.Constant)
                                and isinstance(arg.value, str)
                                and "FROM staff_members" in arg.value
                                for arg in child.args
                            ):
                                staff_query_index = index
                                break

        self.assertIsNotNone(owner_guard_index)
        self.assertIsNotNone(staff_query_index)
        self.assertLess(owner_guard_index, staff_query_index)

    def test_deactivation_button_is_limited_to_active_non_owner_staff(self):
        button_calls = [
            node for node in ast.walk(self.page)
            if isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and node.func.attr == "button"
            and node.args
            and isinstance(node.args[0], ast.JoinedStr)
            and any(
                isinstance(value, ast.Constant)
                and isinstance(value.value, str)
                and "Deactivate " in value.value
                for value in node.args[0].values
            )
        ]
        self.assertEqual(len(button_calls), 1)

        staff_loop = next(
            node for node in ast.walk(self.page)
            if isinstance(node, ast.For)
            and isinstance(node.iter, ast.Name)
            and node.iter.id == "staff_rows"
        )
        guarded_if = next(
            node for node in ast.walk(staff_loop)
            if isinstance(node, ast.If)
            and any(
                isinstance(child, ast.Call)
                and isinstance(child.func, ast.Attribute)
                and child.func.attr == "button"
                and child.args
                and child.args[0] is button_calls[0].args[0]
                for child in ast.walk(node)
            )
        )
        condition = ast.unparse(guarded_if.test)
        self.assertIn("status", condition)
        self.assertIn("'active'", condition)
        self.assertIn("user_id", condition)
        self.assertIn("owner_user_id", condition)


    def test_patient_consent_page_requires_login_before_rendering(self):
        app_path = Path(__file__).resolve().parents[1] / "app.py"
        tree = ast.parse(app_path.read_text(encoding="utf-8"))
        page = next(
            node for node in tree.body
            if isinstance(node, ast.FunctionDef)
            and node.name == "page_patient_consent_centre"
        )
        self.assertIsInstance(page.body[0], ast.If)
        guard = page.body[0]
        self.assertIsInstance(guard.test, ast.UnaryOp)
        self.assertIsInstance(guard.test.op, ast.Not)
        self.assertIsInstance(guard.test.operand, ast.Call)
        self.assertEqual(
            ast.unparse(guard.test.operand.func),
            "require_login",
        )
        self.assertTrue(any(isinstance(node, ast.Return) for node in guard.body))
        rendered = [
            node for node in ast.walk(page)
            if isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id in {
                "render_patient_consent",
                "render_patient_recovery_share_invites",
            }
        ]
        self.assertEqual(len(rendered), 2)
        self.assertTrue(all(node.lineno > guard.lineno for node in rendered))

    def test_professional_recovery_sharing_requires_verified_account(self):
        app_path = Path(__file__).resolve().parents[1] / "app.py"
        tree = ast.parse(app_path.read_text(encoding="utf-8"))
        page = next(
            node for node in tree.body
            if isinstance(node, ast.FunctionDef)
            and node.name == "page_patient_consent_centre"
        )
        guarded = []
        for node in ast.walk(page):
            if not isinstance(node, ast.If):
                continue
            calls_in_condition = [
                child for child in ast.walk(node.test)
                if isinstance(child, ast.Call)
                and ast.unparse(child.func) == "is_verified_professional"
            ]
            if calls_in_condition:
                guarded.append(node)
        self.assertEqual(len(guarded), 1)
        rendered = {
            ast.unparse(node.func)
            for node in ast.walk(guarded[0])
            if isinstance(node, ast.Call)
        }
        self.assertIn("render_professional_consent_view", rendered)
        self.assertIn("render_professional_recovery_sharing", rendered)

    def test_assignment_and_reactivation_use_authorized_backend(self):
        calls = [
            node for node in ast.walk(self.page)
            if isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id == "create_staff_member"
        ]
        self.assertEqual(len(calls), 1)
        keywords = {item.arg: item.value for item in calls[0].keywords}
        self.assertIn("actor_user_id", keywords)
        self.assertEqual(
            ast.unparse(keywords["actor_user_id"]),
            "owner_user_id",
        )


if __name__ == "__main__":
    unittest.main()
