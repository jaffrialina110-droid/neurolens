"""Ensure page-level exceptions are not exposed in the Streamlit UI."""

import ast
import unittest
from pathlib import Path


class PageErrorRedactionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        app_path = Path(__file__).resolve().parents[1] / "app.py"
        tree = ast.parse(app_path.read_text(encoding="utf-8"))
        cls.function = next(
            node for node in tree.body
            if isinstance(node, ast.FunctionDef)
            and node.name == "neurolens_render_current_page"
        )

    def test_raw_exception_is_not_rendered_or_saved_in_session(self):
        calls = [
            node for node in ast.walk(self.function)
            if isinstance(node, ast.Call)
        ]
        forbidden_renderers = {"code", "exception"}
        self.assertFalse(any(
            isinstance(node.func, ast.Attribute)
            and isinstance(node.func.value, ast.Name)
            and node.func.value.id == "st"
            and node.func.attr in forbidden_renderers
            for node in calls
        ))
        constants = {
            node.value for node in ast.walk(self.function)
            if isinstance(node, ast.Constant)
            and isinstance(node.value, str)
        }
        self.assertNotIn("last_error", constants)
        self.assertNotIn("health_log", constants)

    def test_page_failure_uses_generic_support_guidance(self):
        constants = {
            node.value for node in ast.walk(self.function)
            if isinstance(node, ast.Constant)
            and isinstance(node.value, str)
        }
        self.assertIn(
            "Please try again later. If the issue continues, contact support.",
            constants,
        )


if __name__ == "__main__":
    unittest.main()
