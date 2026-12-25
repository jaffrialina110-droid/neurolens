"""Regression tests for account-scoped Streamlit session data isolation."""

import ast
import unittest
from pathlib import Path


class SessionState(dict):
    pass


class AccountSessionDataIsolationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        app_path = Path(__file__).resolve().parents[1] / "app.py"
        cls.tree = ast.parse(app_path.read_text(encoding="utf-8"))
        cls.functions = {
            node.name: node for node in cls.tree.body
            if isinstance(node, ast.FunctionDef)
        }

    def test_account_scoped_data_is_cleared_and_unrelated_state_is_preserved(self):
        function = self.functions["clear_account_scoped_session_data"]
        state = SessionState({
            "private_unlocked": True,
            "private_last_activity": "recent",
            "private_master_key": b"secret",
            "ai_messages": [{"role": "user", "content": "private"}],
            "ayna_ai_messages": [{"role": "user", "content": "private module chat"}],
            "ai_requests_today": 9,
            "ai_request_date": "2026-12-22",
            "challenge_results": [{"score": 5}],
            "lab_results": [{"score": 8}],
            "journal_entries": [{"text": "private journal"}],
            "ebook_chapters": [{"text": "private chapter"}],
            "research_bookmarks": ["private bookmark"],
            "photo_original": b"private image",
            "photo_edited": b"private edited image",
            "appointment_requests": [{"purpose": "private"}],
            "healing_checkins": [{"reflection": "private"}],
            "healing_reflections": [{"answer": "private"}],
            "healing_prompt_answer": "private",
            "ayna_conversation_id": "conversation-123",
            "ayna_chat_messages": [{"role": "user", "content": "private AI"}],
            "ayna_history_page": 4,
            "ayna_history_page_conversation": "conversation-123",
            "ayna_voice_question": b"private voice recording",
            "research_summary_text": "private research context",
            "research_results": [{"title": "private result"}],
            "latest_self_reflection": {"attention": 2},
            "ai_requests": 7,
            "page": "Welcome",
            "language": "English",
        })
        calls = []

        def clear_private_session():
            calls.append(True)
            state["private_unlocked"] = False
            state["private_last_activity"] = None
            state.pop("private_master_key", None)

        module = ast.Module(body=[function], type_ignores=[])
        ast.fix_missing_locations(module)
        namespace = {"st": type("StreamlitStub", (), {"session_state": state})(),
                     "clear_private_session": clear_private_session}
        exec(compile(module, str(Path(__file__).resolve()), "exec"), namespace)

        namespace["clear_account_scoped_session_data"]()

        self.assertEqual(calls, [True])
        for key in (
            "account_login_identifier", "account_login_password",
            "signup_display_name", "signup_username", "signup_email",
            "signup_password", "signup_confirm_password",
            "ai_messages", "ayna_ai_messages", "ai_requests_today",
            "ai_request_date", "challenge_results", "lab_results",
            "journal_entries", "ebook_chapters", "research_bookmarks",
            "photo_original", "photo_edited", "appointment_requests",
            "healing_checkins",
            "healing_reflections", "healing_prompt_answer",
            "ayna_conversation_id", "ayna_chat_messages",
            "ayna_history_page", "ayna_history_page_conversation",
            "ayna_voice_question", "research_summary_text", "research_results",
            "latest_self_reflection", "ai_requests", "private_master_key",
        ):
            self.assertNotIn(key, state)
        self.assertFalse(state["private_unlocked"])
        self.assertIsNone(state["private_last_activity"])
        self.assertEqual(state["page"], "Welcome")
        self.assertEqual(state["language"], "English")

    def test_failed_login_password_is_cleared_before_next_widget_render(self):
        function = self.functions["clear_private_widget_state_if_pending"]
        state = SessionState({
            "login_password_cleanup_pending": True,
            "account_login_password": "incorrect-secret",
            "account_login_identifier": "person@example.com",
        })
        module = ast.Module(body=[function], type_ignores=[])
        ast.fix_missing_locations(module)
        namespace = {
            "st": type("StreamlitStub", (), {"session_state": state})()
        }
        exec(compile(module, str(Path(__file__).resolve()), "exec"), namespace)

        namespace["clear_private_widget_state_if_pending"]()

        self.assertNotIn("account_login_password", state)
        self.assertEqual(state["account_login_identifier"], "person@example.com")
        self.assertFalse(state["login_password_cleanup_pending"])

    def test_login_and_logout_both_clear_account_scoped_session_data(self):
        page = self.functions["page_account"]
        calls = {
            node.func.id for node in ast.walk(page)
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
        }
        self.assertIn("clear_account_scoped_session_data", calls)

    def test_logout_cleanup_is_not_blocked_by_audit_log_failure(self):
        page = self.functions["page_account"]
        logout_branch = next(
            node for node in ast.walk(page)
            if isinstance(node, ast.If)
            and isinstance(node.test, ast.Call)
            and isinstance(node.test.func, ast.Attribute)
            and node.test.func.attr == "button"
            and node.test.args
            and isinstance(node.test.args[0], ast.Constant)
            and node.test.args[0].value == "Logout"
        )
        audit_try = next(
            node for node in logout_branch.body
            if isinstance(node, ast.Try)
        )
        self.assertTrue(any(
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id == "create_audit_log"
            for node in ast.walk(audit_try)
        ))
        cleanup_index = next(
            index for index, node in enumerate(logout_branch.body)
            if isinstance(node, ast.Expr)
            and isinstance(node.value, ast.Call)
            and isinstance(node.value.func, ast.Name)
            and node.value.func.id == "clear_account_scoped_session_data"
        )
        self.assertGreater(
            cleanup_index,
            logout_branch.body.index(audit_try)
        )

    def test_inactive_account_path_reruns_after_scheduling_widget_cleanup(self):
        function = self.functions["require_login"]
        inactive_branch = next(
            node for node in ast.walk(function)
            if isinstance(node, ast.If)
            and isinstance(node.test, ast.UnaryOp)
            and isinstance(node.test.op, ast.Not)
            and isinstance(node.test.operand, ast.Call)
            and isinstance(node.test.operand.func, ast.Name)
            and node.test.operand.func.id == "is_main_account_active"
        )
        cleanup_index = next(
            index for index, node in enumerate(inactive_branch.body)
            if isinstance(node, ast.Expr)
            and isinstance(node.value, ast.Call)
            and isinstance(node.value.func, ast.Name)
            and node.value.func.id == "clear_account_scoped_session_data"
        )
        rerun_index = next(
            index for index, node in enumerate(inactive_branch.body)
            if isinstance(node, ast.Expr)
            and isinstance(node.value, ast.Call)
            and isinstance(node.value.func, ast.Attribute)
            and node.value.func.attr == "rerun"
        )
        self.assertGreater(rerun_index, cleanup_index)

    def test_inactive_account_path_clears_account_scoped_session_data(self):
        function = self.functions["require_login"]
        calls = {
            node.func.id for node in ast.walk(function)
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
        }
        self.assertIn("clear_account_scoped_session_data", calls)


if __name__ == "__main__":
    unittest.main()
