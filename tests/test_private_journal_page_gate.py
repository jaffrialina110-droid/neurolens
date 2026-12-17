"""Page-level access-gate tests for the legacy Private Journal UI."""
import ast
import unittest
from pathlib import Path
from types import SimpleNamespace


ROOT = Path(__file__).resolve().parents[1]
SOURCE = (ROOT / "app.py").read_text(encoding="utf-8")
TREE = ast.parse(SOURCE, filename="app.py")


def production_function(name):
    for node in TREE.body:
        if isinstance(node, ast.FunctionDef) and node.name == name:
            module = ast.Module(body=[node], type_ignores=[])
            ast.fix_missing_locations(module)
            return compile(module, "app.py", "exec")
    raise AssertionError(f"Missing production function: {name}")


class PrivateJournalPageGateTests(unittest.TestCase):
    def test_logged_out_page_returns_before_vault_database_read(self):
        calls = []
        session = SimpleNamespace(
            session_state=SimpleNamespace(user_id=None),
            title=lambda *_args, **_kwargs: None,
            caption=lambda *_args, **_kwargs: None,
        )
        namespace = {
            "st": session,
            "render_brand_header": lambda: None,
            "ayna_active_language": lambda: "English",
            "translate_text": lambda value, _language: value,
            "require_login": lambda: False,
            "db_fetch_one": lambda *_args, **_kwargs: calls.append("db_read"),
            "Fernet": object,
        }
        exec(production_function("page_private_journal"), namespace)
        namespace["page_private_journal"]()
        self.assertEqual(calls, [])

    def test_page_checks_login_before_vault_lookup_and_unlock_before_entries(self):
        node = next(
            item for item in TREE.body
            if isinstance(item, ast.FunctionDef)
            and item.name == "page_private_journal"
        )
        source = ast.get_source_segment(SOURCE, node)
        login_gate = source.index("if not require_login():")
        vault_lookup = source.index("vault = db_fetch_one(")
        unlock_gate = source.index("if not private_session_active():")
        entry_load = source.index("get_private_journal_entries()")
        self.assertLess(login_gate, vault_lookup)
        self.assertLess(unlock_gate, entry_load)

    def test_private_content_is_not_rendered_before_unlock_gate(self):
        node = next(
            item for item in TREE.body
            if isinstance(item, ast.FunctionDef)
            and item.name == "page_private_journal"
        )
        source = ast.get_source_segment(SOURCE, node)
        unlock_gate = source.index("if not private_session_active():")
        content_render = source.index("get_private_journal_entries()")
        self.assertLess(unlock_gate, content_render)
        self.assertIn("return", source[unlock_gate:content_render])


if __name__ == "__main__":
    unittest.main()
