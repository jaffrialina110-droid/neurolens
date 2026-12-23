"""Regression tests for clearing stale Ayna chat history on reload."""

import ast
import unittest
from pathlib import Path


class AynaHistoryReloadTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        app_path = Path(__file__).resolve().parents[1] / "app.py"
        tree = ast.parse(app_path.read_text(encoding="utf-8"))
        cls.page = next(
            node for node in tree.body
            if isinstance(node, ast.FunctionDef)
            and node.name == "page_ayna_ai"
        )

    def test_empty_database_history_replaces_stale_session_messages(self):
        conversation_block = next(
            node for node in self.page.body
            if isinstance(node, ast.If)
            and isinstance(node.test, ast.Name)
            and node.test.id == "conversation_id"
        )

        assignments = [
            node for node in conversation_block.body
            if isinstance(node, ast.Assign)
            and any(
                isinstance(target, ast.Attribute)
                and target.attr == "ayna_chat_messages"
                for target in node.targets
            )
        ]
        self.assertEqual(len(assignments), 1)

        value = assignments[0].value
        self.assertIsInstance(value, ast.ListComp)
        self.assertIsInstance(value.generators[0].iter, ast.Name)
        self.assertEqual(value.generators[0].iter.id, "saved_messages")


if __name__ == "__main__":
    unittest.main()
