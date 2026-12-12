"""Contract tests for one-time replacement recovery-code acknowledgement."""

import ast
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SOURCE = (ROOT / "app.py").read_text(encoding="utf-8")
TREE = ast.parse(SOURCE, filename="app.py")


def function_source(name):
    for node in TREE.body:
        if isinstance(node, ast.FunctionDef) and node.name == name:
            return ast.get_source_segment(SOURCE, node)
    raise AssertionError(f"Missing function: {name}")


class PrivateRecoveryCodeAcknowledgementTests(unittest.TestCase):
    def test_replacement_code_remains_in_session_until_acknowledged(self):
        source = function_source("page_private_journal")
        read_position = source.index('st.session_state.get(\n                "private_new_recovery_code"')
        display_position = source.index("st.code(pending_recovery_code)", read_position)
        button_position = source.index('key="confirm_private_recovery_code_saved"', display_position)
        clear_position = source.index('st.session_state.pop("private_new_recovery_code", None)', button_position)
        self.assertLess(read_position, display_position)
        self.assertLess(display_position, button_position)
        self.assertLess(button_position, clear_position)

    def test_acknowledgement_is_explicit_and_user_facing(self):
        source = function_source("page_private_journal")
        self.assertIn("I have saved my recovery code", source)
        self.assertIn("The previous code is no longer valid", source)
        self.assertIn("Save this code somewhere safe before continuing", source)

    def test_recovery_code_is_not_persisted_by_acknowledgement_ui(self):
        source = function_source("page_private_journal")
        self.assertNotIn("INSERT INTO", source[source.index("pending_recovery_code"):])
        self.assertNotIn("UPDATE journal_vault", source[source.index("pending_recovery_code"):])


if __name__ == "__main__":
    unittest.main()
