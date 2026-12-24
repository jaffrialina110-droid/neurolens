"""Ensure Research Library API errors are not disclosed to app users."""

import ast
import unittest
from pathlib import Path


class ResearchSearchErrorRedactionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        app_path = Path(__file__).resolve().parents[1] / "app.py"
        tree = ast.parse(app_path.read_text(encoding="utf-8"))
        cls.function = next(
            node for node in tree.body
            if isinstance(node, ast.FunctionDef)
            and node.name == "search_europe_pmc"
        )

    def test_external_exception_is_not_interpolated_into_ui_message(self):
        error_calls = [
            node for node in ast.walk(self.function)
            if isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and isinstance(node.func.value, ast.Name)
            and node.func.value.id == "st"
            and node.func.attr in {"error", "warning", "exception"}
        ]
        self.assertEqual(len(error_calls), 1)
        message = error_calls[0].args[0]
        self.assertIsInstance(message, ast.Constant)
        self.assertEqual(
            message.value,
            "Research search is temporarily unavailable. Please try again later.",
        )

    def test_search_failure_returns_empty_results(self):
        handlers = [
            node for node in self.function.body
            if isinstance(node, ast.Try)
        ]
        self.assertTrue(handlers)
        self.assertTrue(any(
            isinstance(node, ast.Return)
            and isinstance(node.value, ast.List)
            and not node.value.elts
            for handler in handlers
            for node in handler.handlers[0].body
        ))


if __name__ == "__main__":
    unittest.main()
