"""Regression tests ensuring the legacy private-chat prototype fails closed."""

import ast
import pathlib
import unittest


ROOT = pathlib.Path(__file__).resolve().parents[1]
SOURCE = (ROOT / "modules" / "security.py").read_text(encoding="utf-8")
TREE = ast.parse(SOURCE)


class LegacyPrivateSecurityDisabledTests(unittest.TestCase):
    def test_legacy_module_contains_no_default_pin_or_weak_pin_hash(self):
        self.assertNotIn("1234", SOURCE)
        self.assertNotIn("DEFAULT_PIN_HASH", SOURCE)
        self.assertNotIn("hashlib.sha256", SOURCE)
        self.assertNotIn("security_pin_hash", SOURCE)

    def test_legacy_private_chat_and_ai_handlers_are_not_exposed(self):
        function_names = {
            node.name for node in TREE.body if isinstance(node, ast.FunctionDef)
        }
        self.assertEqual(function_names, {"security_screen", "render"})
        self.assertNotIn("_private_chat", function_names)
        self.assertNotIn("_ask_private_ai", function_names)

    def test_render_delegates_only_to_fail_closed_screen(self):
        render = next(
            node for node in TREE.body
            if isinstance(node, ast.FunctionDef) and node.name == "render"
        )
        calls = [
            node.func.id for node in ast.walk(render)
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
        ]
        self.assertEqual(calls, ["security_screen"])

    def test_screen_displays_disabled_notice_instead_of_unlocking(self):
        screen = next(
            node for node in TREE.body
            if isinstance(node, ast.FunctionDef) and node.name == "security_screen"
        )
        source_segment = ast.get_source_segment(SOURCE, screen)
        self.assertIn("st.error", source_segment)
        self.assertIn("st.info", source_segment)
        self.assertNotIn("text_input", source_segment)
        self.assertNotIn("chat_input", source_segment)


if __name__ == "__main__":
    unittest.main()
