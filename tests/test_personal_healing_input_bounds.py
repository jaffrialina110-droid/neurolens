"""Regression tests for Personal Healing reflection input limits."""

import ast
import unittest
from pathlib import Path


class PersonalHealingInputBoundsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        source = Path(__file__).resolve().parents[1] / "app.py"
        cls.tree = ast.parse(source.read_text(encoding="utf-8"))
        cls.functions = {
            node.name: node for node in cls.tree.body
            if isinstance(node, ast.FunctionDef)
        }

    def _text_area_limits(self, function_name):
        function = self.functions[function_name]
        limits = {}
        for node in ast.walk(function):
            if not isinstance(node, ast.Call):
                continue
            if not isinstance(node.func, ast.Attribute) or node.func.attr != "text_area":
                continue
            label = node.args[0].value if node.args and isinstance(node.args[0], ast.Constant) else None
            for keyword in node.keywords:
                if keyword.arg == "max_chars" and isinstance(keyword.value, ast.Constant):
                    limits[label] = keyword.value.value
        return limits

    def test_checkin_reflection_is_limited(self):
        limits = self._text_area_limits("page_personal_healing")
        self.assertEqual(
            limits["Would you like to write what is on your mind?"],
            1500,
        )

    def test_prompt_reflection_is_limited(self):
        limits = self._text_area_limits("page_personal_healing")
        self.assertEqual(limits["Your reflection"], 1200)


if __name__ == "__main__":
    unittest.main()
