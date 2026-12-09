"""Page-level authentication boundary tests for appointments."""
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
        if isinstance(node, ast.FunctionDef) and node.name == "page_appointments"
    )
    module = ast.Module(body=[page], type_ignores=[])
    ast.fix_missing_locations(module)
    return compile(module, "app.py", "exec")


class AppointmentsPageSessionGateTests(unittest.TestCase):
    def run_page(self, session_state, login_valid):
        warnings = []
        storage_initializations = []
        st = SimpleNamespace(
            session_state=session_state,
            warning=warnings.append,
        )
        namespace = {
            "st": st,
            "require_login": lambda: login_valid,
            "initialize_appointment_table": lambda: storage_initializations.append(True),
            "ayna_active_language": lambda: "English",
            "translate_text": lambda value, _language: value,
        }
        exec(extract_page(), namespace)
        namespace["page_appointments"]()
        return warnings, storage_initializations

    def test_revoked_session_returns_before_storage_or_page_render(self):
        warnings, storage_initializations = self.run_page(
            {
                "authenticated": False,
                "user": {"id": "account-A"},
                "user_id": "account-A",
            },
            login_valid=False,
        )
        self.assertEqual(warnings, [])
        self.assertEqual(storage_initializations, [])

    def test_cached_user_mismatch_returns_before_storage_or_page_render(self):
        warnings, storage_initializations = self.run_page(
            {
                "authenticated": True,
                "user": {"id": "account-A"},
                "user_id": "account-B",
            },
            login_valid=True,
        )
        self.assertEqual(
            warnings,
            ["Please log in again to access your appointment requests."],
        )
        self.assertEqual(storage_initializations, [])


if __name__ == "__main__":
    unittest.main()
