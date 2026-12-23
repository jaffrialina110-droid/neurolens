"""Regression checks for Ayna text-chat persistence feedback."""

import ast
import unittest
from pathlib import Path


class AynaTextPersistenceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        app_path = Path(__file__).resolve().parents[1] / "app.py"
        tree = ast.parse(app_path.read_text(encoding="utf-8"))
        cls.page = next(
            node for node in tree.body
            if isinstance(node, ast.FunctionDef)
            and node.name == "page_ayna_ai"
        )
        cls.source = app_path.read_text(encoding="utf-8")

    def test_text_chat_checks_both_persistence_results(self):
        assignments = [
            node for node in ast.walk(self.page)
            if isinstance(node, ast.Assign)
            and isinstance(node.targets[0], ast.Name)
            and node.targets[0].id in ("user_saved", "assistant_saved")
        ]
        names = {node.targets[0].id for node in assignments}
        self.assertEqual(names, {"user_saved", "assistant_saved"})

    def test_text_chat_warns_when_history_is_not_saved(self):
        self.assertIn(
            "if not conversation_id or not user_saved or not assistant_saved:",
            self.source,
        )
        self.assertIn("could not be fully saved", self.source)
        self.assertIn("account chat history", self.source)
        self.assertIn(
            "Your question and Ayna's answer are saved to your account chat history.",
            self.source,
        )
        self.assertNotIn("saved privately", self.source)


if __name__ == "__main__":
    unittest.main()
