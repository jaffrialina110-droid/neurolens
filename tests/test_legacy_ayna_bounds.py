"""Regression checks for the inactive legacy Ayna chat module."""

import ast
import unittest
from pathlib import Path


class LegacyAynaBoundsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        path = (
            Path(__file__).resolve().parents[1]
            / "modules" / "modules" / "modules" / "modules" / "ayna_ai.py"
        )
        cls.source = path.read_text(encoding="utf-8")
        cls.tree = ast.parse(cls.source)

    def test_input_and_history_limits_are_declared(self):
        expected = {
            "MAX_INPUT_CHARS": 4000,
            "MAX_SESSION_MESSAGES": 50,
            "MAX_HISTORY_MESSAGES": 8,
            "MAX_HISTORY_MESSAGE_CHARS": 4000,
            "MAX_RESPONSE_CHARS": 12000,
        }
        for name, value in expected.items():
            assignment = next(
                node for node in self.tree.body
                if isinstance(node, ast.Assign)
                and any(
                    isinstance(target, ast.Name) and target.id == name
                    for target in node.targets
                )
            )
            self.assertEqual(ast.literal_eval(assignment.value), value)

    def test_chat_input_has_character_limit(self):
        self.assertIn(
            'st.chat_input("Ask Ayna anything...", max_chars=MAX_INPUT_CHARS)',
            self.source,
        )

    def test_history_and_response_are_bounded(self):
        self.assertIn("[-MAX_SESSION_MESSAGES:]", self.source)
        self.assertIn("[-MAX_HISTORY_MESSAGES:]", self.source)
        self.assertIn("[:MAX_HISTORY_MESSAGE_CHARS]", self.source)
        self.assertIn("[:MAX_RESPONSE_CHARS]", self.source)


if __name__ == "__main__":
    unittest.main()
