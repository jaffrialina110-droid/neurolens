"""Runtime guard tests for the private Ask Ayna page."""
import ast
import unittest
from pathlib import Path
from types import SimpleNamespace


ROOT = Path(__file__).resolve().parents[1]
APP_SOURCE = (ROOT / "app.py").read_text(encoding="utf-8")


def extract_page():
    tree = ast.parse(APP_SOURCE, filename="app.py")
    page = next(
        node for node in tree.body
        if isinstance(node, ast.FunctionDef) and node.name == "page_ayna_ai"
    )
    module = ast.Module(body=[page], type_ignores=[])
    ast.fix_missing_locations(module)
    return compile(module, "app.py", "exec")


class PrivateAynaPageSessionGateTests(unittest.TestCase):
    def run_page(self, session_state, login_valid):
        warnings = []
        st = SimpleNamespace(
            session_state=session_state,
            warning=warnings.append,
        )
        namespace = {
            "st": st,
            "require_login": lambda: login_valid,
            "ayna_active_language": lambda: "English",
            "translate_text": lambda value, _language: value,
        }
        exec(extract_page(), namespace)
        namespace["page_ayna_ai"]()
        return warnings

    def test_revoked_session_returns_before_private_workspace_render(self):
        warnings = self.run_page(
            {
                "authenticated": False,
                "user": {"id": "account-A"},
                "user_id": "account-A",
                "ayna_chat_messages": [
                    {"role": "user", "content": "private conversation"}
                ],
                "research_summary_text": "private research context",
            },
            login_valid=False,
        )
        self.assertEqual(warnings, [])

    def test_cached_user_identity_mismatch_returns_before_private_workspace(self):
        warnings = self.run_page(
            {
                "authenticated": True,
                "user": {"id": "account-A"},
                "user_id": "account-B",
                "ayna_chat_messages": [
                    {"role": "user", "content": "private conversation"}
                ],
                "research_summary_text": "private research context",
            },
            login_valid=True,
        )
        self.assertEqual(
            warnings,
            ["Please log in again to access your private AI workspace."],
        )


if __name__ == "__main__":
    unittest.main()
