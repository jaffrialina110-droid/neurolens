"""Regression tests for deferred private widget-state cleanup."""

import ast
from datetime import datetime, timedelta
from pathlib import Path
import unittest


class SessionState(dict):
    def __getattr__(self, name):
        try:
            return self[name]
        except KeyError as error:
            raise AttributeError(name) from error

    def __setattr__(self, name, value):
        self[name] = value


class PrivateWidgetStateCleanupTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        app_path = Path(__file__).resolve().parents[1] / "app.py"
        cls.tree = ast.parse(app_path.read_text(encoding="utf-8"))
        wanted = {
            "clear_private_session",
            "clear_private_widget_state_if_pending",
            "private_session_active",
            "run_neurolens",
            "page_private_journal",
            "page_personal_ebook",
        }
        cls.functions = {
            node.name: node for node in cls.tree.body
            if isinstance(node, ast.FunctionDef) and node.name in wanted
        }
        missing = wanted - set(cls.functions)
        if missing:
            raise AssertionError(f"Missing functions: {sorted(missing)}")

    def execute_helpers(self, state):
        helper_names = (
            "clear_private_session",
            "clear_private_widget_state_if_pending",
            "private_session_active",
        )
        module = ast.Module(
            body=[self.functions[name] for name in helper_names],
            type_ignores=[],
        )
        ast.fix_missing_locations(module)
        streamlit_stub = type(
            "StreamlitStub",
            (),
            {
                "session_state": state,
                "rerun": lambda self: state.__setitem__(
                    "rerun_requested", True
                ),
            },
        )()
        namespace = {
            "st": streamlit_stub,
            "datetime": datetime,
        }
        exec(compile(module, "app.py", "exec"), namespace)
        return namespace

    def test_lock_marks_sensitive_widgets_for_deferred_cleanup(self):
        state = SessionState(
            private_unlocked=True,
            private_last_activity="recent",
            private_master_key="secret-key",
            journal_entry_draft="unsaved journal text",
            ebook_chapter_content="unsaved chapter",
        )
        helpers = self.execute_helpers(state)

        helpers["clear_private_session"]()

        self.assertFalse(state.private_unlocked)
        self.assertIsNone(state.private_last_activity)
        self.assertNotIn("private_master_key", state)
        self.assertTrue(state.private_widget_cleanup_pending)
        # Do not mutate widget values in the same run that instantiated them.
        self.assertEqual(state.journal_entry_draft, "unsaved journal text")

    def test_pending_cleanup_removes_private_fields_and_preserves_unrelated_state(self):
        private_keys = (
            "account_login_password",
            "signup_password",
            "signup_confirm_password",
            "journal_new_pin",
            "journal_confirm_pin",
            "journal_unlock_pin",
            "journal_recovery_code",
            "journal_recovery_new_pin",
            "journal_entry_draft",
            "ebook_unlock_pin",
            "ebook_chapter_title",
            "ebook_chapter_content",
            "ebook_export_title",
        )
        state = SessionState(
            private_widget_cleanup_pending=True,
            page="Welcome",
            language="English",
            ordinary_draft="keep this",
            **{key: "sensitive value" for key in private_keys},
        )
        helpers = self.execute_helpers(state)

        self.assertTrue(helpers["clear_private_widget_state_if_pending"]())

        for key in private_keys:
            self.assertNotIn(key, state)
        self.assertFalse(state.private_widget_cleanup_pending)
        self.assertEqual(state.page, "Welcome")
        self.assertEqual(state.language, "English")
        self.assertEqual(state.ordinary_draft, "keep this")

    def test_cleanup_is_noop_when_no_marker_is_pending(self):
        state = SessionState(
            private_widget_cleanup_pending=False,
            journal_entry_draft="keep while vault remains unlocked",
        )
        helpers = self.execute_helpers(state)

        self.assertFalse(helpers["clear_private_widget_state_if_pending"]())
        self.assertEqual(
            state.journal_entry_draft,
            "keep while vault remains unlocked",
        )

    def test_cleanup_runs_before_page_widgets_are_rendered(self):
        run_function = self.functions["run_neurolens"]
        calls = [
            node.value.func.id for node in run_function.body
            if isinstance(node, ast.Expr)
            and isinstance(node.value, ast.Call)
            and isinstance(node.value.func, ast.Name)
        ]
        self.assertGreaterEqual(len(calls), 1)
        self.assertEqual(calls[0], "clear_private_widget_state_if_pending")

    def test_ordinary_locked_page_does_not_schedule_cleanup(self):
        state = SessionState(
            private_unlocked=False,
            private_last_activity=None,
            private_widget_cleanup_pending=False,
        )
        helpers = self.execute_helpers(state)

        self.assertFalse(helpers["private_session_active"]())
        self.assertFalse(state.private_widget_cleanup_pending)

    def test_stale_unlock_state_schedules_cleanup(self):
        state = SessionState(
            private_unlocked=True,
            private_last_activity=datetime.now() - timedelta(minutes=1),
            private_widget_cleanup_pending=False,
        )
        helpers = self.execute_helpers(state)

        self.assertFalse(helpers["private_session_active"]())
        self.assertFalse(state.private_unlocked)
        self.assertTrue(state.private_widget_cleanup_pending)
        self.assertTrue(state.rerun_requested)

    def test_idle_timeout_clears_key_and_requests_rerun(self):
        state = SessionState(
            private_unlocked=True,
            private_last_activity=datetime.now() - timedelta(minutes=11),
            private_master_key="test-master-key",
            private_widget_cleanup_pending=False,
        )
        helpers = self.execute_helpers(state)

        self.assertFalse(
            helpers["private_session_active"](timeout_minutes=10)
        )
        self.assertFalse(state.private_unlocked)
        self.assertIsNone(state.private_last_activity)
        self.assertNotIn("private_master_key", state)
        self.assertTrue(state.private_widget_cleanup_pending)
        self.assertTrue(state.rerun_requested)

    def test_private_editors_have_stable_keys(self):
        for page_name, expected_keys in (
            ("page_private_journal", {"journal_entry_draft"}),
            (
                "page_personal_ebook",
                {"ebook_chapter_title", "ebook_chapter_content", "ebook_export_title"},
            ),
        ):
            page = self.functions[page_name]
            found = {
                keyword.value.value
                for node in ast.walk(page)
                if isinstance(node, ast.Call)
                for keyword in node.keywords
                if keyword.arg == "key"
                and isinstance(keyword.value, ast.Constant)
                and isinstance(keyword.value.value, str)
            }
            self.assertTrue(expected_keys.issubset(found), page_name)

    def test_ebook_page_has_explicit_lock_action(self):
        page = self.functions["page_personal_ebook"]
        lock_buttons = [
            node for node in ast.walk(page)
            if isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and node.func.attr == "button"
            and node.args
            and isinstance(node.args[0], ast.Constant)
            and node.args[0].value == "Lock My Private eBook"
        ]
        self.assertEqual(len(lock_buttons), 1)


if __name__ == "__main__":
    unittest.main()
