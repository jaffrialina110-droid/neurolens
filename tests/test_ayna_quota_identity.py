"""Ensure Ayna daily quota uses the authenticated account identity."""

import ast
import unittest
from pathlib import Path


class AynaQuotaIdentityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        app_path = Path(__file__).resolve().parents[1] / "app.py"
        cls.source = app_path.read_text(encoding="utf-8")
        cls.tree = ast.parse(cls.source)

    def test_generator_accepts_explicit_authenticated_user_id(self):
        node = next(
            item for item in self.tree.body
            if isinstance(item, ast.FunctionDef)
            and item.name == "ayna_generate_response"
        )
        args = [arg.arg for arg in node.args.args]
        self.assertIn("user_id", args)
        self.assertNotIn(
            'st.session_state.get("user_id")',
            ast.get_source_segment(self.source, node)
        )

    def test_pre_reserved_quota_is_released_when_generator_is_unconfigured(self):
        node = next(
            item for item in self.tree.body
            if isinstance(item, ast.FunctionDef)
            and item.name == "ayna_generate_response"
        )
        guard = next(
            item for item in node.body
            if isinstance(item, ast.If)
            and isinstance(item.test, ast.BoolOp)
        )
        guard_source = ast.get_source_segment(self.source, guard)
        self.assertIn("if quota_reservation_id:", guard_source)
        self.assertIn("ayna_release_daily_request(quota_reservation_id)", guard_source)

    def test_ayna_page_uses_validated_current_account(self):
        node = next(
            item for item in self.tree.body
            if isinstance(item, ast.FunctionDef)
            and item.name == "page_ayna_ai"
        )
        assignments = [
            item for item in ast.walk(node)
            if isinstance(item, ast.Assign)
            and any(
                isinstance(target, ast.Name) and target.id == "user"
                for target in item.targets
            )
        ]
        self.assertTrue(any(
            isinstance(item.value, ast.Call)
            and isinstance(item.value.func, ast.Name)
            and item.value.func.id == "current_user"
            for item in assignments
        ))

    def test_text_and_voice_callers_pass_authenticated_account_id(self):
        node = next(
            item for item in self.tree.body
            if isinstance(item, ast.FunctionDef)
            and item.name == "page_ayna_ai"
        )
        calls = [
            item for item in ast.walk(node)
            if isinstance(item, ast.Call)
            and isinstance(item.func, ast.Name)
            and item.func.id == "ayna_generate_response"
        ]
        self.assertEqual(len(calls), 2)
        for call in calls:
            supplied = {
                keyword.arg: keyword.value
                for keyword in call.keywords
            }
            self.assertIn("user_id", supplied)
            self.assertIsInstance(supplied["user_id"], ast.Name)
            self.assertEqual(supplied["user_id"].id, "user_id")


if __name__ == "__main__":
    unittest.main()
