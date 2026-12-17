"""Account-bound Research Library to Ask Ayna handoff tests."""
import ast
import unittest
from pathlib import Path
from types import SimpleNamespace


ROOT = Path(__file__).resolve().parents[1]
APP_SOURCE = (ROOT / "app.py").read_text(encoding="utf-8")


def extract_helper():
    tree = ast.parse(APP_SOURCE, filename="app.py")
    helper = next(
        node for node in tree.body
        if isinstance(node, ast.FunctionDef)
        and node.name == "attach_research_summary_to_ai"
    )
    module = ast.Module(body=[helper], type_ignores=[])
    ast.fix_missing_locations(module)
    return compile(module, "app.py", "exec")


class ResearchSummaryHandoffTests(unittest.TestCase):
    def run_helper(self, session, login_valid, summary):
        namespace = {
            "st": SimpleNamespace(session_state=session),
            "require_login": lambda: login_valid,
        }
        exec(extract_helper(), namespace)
        return namespace["attach_research_summary_to_ai"](summary)

    def test_revoked_session_cannot_attach_private_ai_context(self):
        session = {"user_id": "account-a", "user": {"id": "account-a"}}
        self.assertFalse(self.run_helper(session, False, "private abstract"))
        self.assertNotIn("research_summary_text", session)
        self.assertNotIn("page", session)

    def test_mismatched_cached_identity_cannot_attach_context(self):
        session = {"user_id": "account-b", "user": {"id": "account-a"}}
        self.assertFalse(self.run_helper(session, True, "private abstract"))
        self.assertNotIn("research_summary_text", session)
        self.assertNotIn("page", session)

    def test_valid_account_can_attach_nonempty_summary(self):
        session = {"user_id": "account-a", "user": {"id": "account-a"}}
        self.assertTrue(self.run_helper(session, True, "Title: study"))
        self.assertEqual(session["research_summary_text"], "Title: study")
        self.assertEqual(session["page"], "Ask Ayna AI")

    def test_empty_or_non_string_summary_is_rejected(self):
        for summary in ("", "   ", None, {"abstract": "text"}):
            session = {"user_id": "account-a", "user": {"id": "account-a"}}
            self.assertFalse(self.run_helper(session, True, summary))
            self.assertNotIn("research_summary_text", session)


if __name__ == "__main__":
    unittest.main()
