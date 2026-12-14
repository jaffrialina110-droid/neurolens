"""Source-contract checks for the Private Ask Ayna app integration."""

import ast
from pathlib import Path
import unittest


APP_SOURCE = Path(__file__).resolve().parents[1] / "app.py"
SOURCE = APP_SOURCE.read_text(encoding="utf-8")
TREE = ast.parse(SOURCE)


def function_node(name):
    for node in TREE.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == name:
            return node
    raise AssertionError("Missing function: " + name)


def called_names(node):
    return {
        child.func.id
        for child in ast.walk(node)
        if isinstance(child, ast.Call) and isinstance(child.func, ast.Name)
    }


class PrivateAskAynaPageContractTests(unittest.TestCase):
    def test_page_requires_login_vault_key_and_separate_store(self):
        node = function_node("page_private_ask_ayna")
        calls = called_names(node)
        self.assertIn("require_login", calls)
        self.assertIn("private_session_master_key", calls)
        self.assertIn("SqlitePrivateAskAynaStore", calls)
        self.assertIn("encrypt_private_data", {
            child.id for child in ast.walk(node) if isinstance(child, ast.Name)
        })
        self.assertNotIn("ayna_save_message", calls)
        self.assertNotIn("ayna_load_messages", calls)

    def test_private_ai_prompt_does_not_attach_normal_research_context(self):
        node = function_node("private_ask_ayna_generate_response")
        calls = called_names(node)
        self.assertIn("ayna_system_prompt", calls)
        self.assertNotIn("ayna_generate_response", calls)
        identifiers = {
            child.id for child in ast.walk(node) if isinstance(child, ast.Name)
        }
        self.assertNotIn("research_summary_text", identifiers)

    def test_private_page_is_exposed_and_feature_audit_updated(self):
        self.assertIn('"Private Ask Ayna"', SOURCE)
        self.assertIn('"page_private_ask_ayna"', SOURCE)
        self.assertIn("Staging UI and encrypted storage integrated", SOURCE)

    def test_page_discloses_gemini_provider_transfer(self):
        node = function_node("page_private_ask_ayna")
        literals = [
            child.value for child in ast.walk(node)
            if isinstance(child, ast.Constant) and isinstance(child.value, str)
        ]
        combined = " ".join(literals).lower()
        self.assertIn("sent to the configured gemini service", combined)


if __name__ == "__main__":
    unittest.main()
