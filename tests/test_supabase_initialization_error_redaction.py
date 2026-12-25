"""Regression checks for safe Supabase initialization error handling."""

import ast
import unittest
from pathlib import Path


class SupabaseInitializationErrorTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        app_path = Path(__file__).resolve().parents[1] / "app.py"
        cls.tree = ast.parse(app_path.read_text(encoding="utf-8"))

    def test_supabase_exception_is_not_retained_verbatim(self):
        handlers = [
            node
            for node in ast.walk(self.tree)
            if isinstance(node, ast.ExceptHandler)
            and isinstance(node.type, ast.Name)
            and node.type.id == "Exception"
            and any(
                isinstance(child, ast.Assign)
                and any(
                    isinstance(target, ast.Name)
                    and target.id == "supabase_error"
                    for target in child.targets
                )
                for child in node.body
            )
        ]
        self.assertEqual(len(handlers), 1)
        assignment = next(
            child
            for child in handlers[0].body
            if isinstance(child, ast.Assign)
            and any(
                isinstance(target, ast.Name)
                and target.id == "supabase_error"
                for target in child.targets
            )
        )
        self.assertIsInstance(assignment.value, ast.Constant)
        self.assertEqual(
            assignment.value.value,
            "Supabase initialization failed.",
        )

    def test_supabase_error_value_is_not_rendered_or_logged(self):
        source = Path(__file__).resolve().parents[1] / "app.py"
        tree = ast.parse(source.read_text(encoding="utf-8"))
        references = [
            node
            for node in ast.walk(tree)
            if isinstance(node, ast.Name)
            and node.id == "supabase_error"
            and isinstance(node.ctx, ast.Load)
        ]
        self.assertEqual(references, [])


if __name__ == "__main__":
    unittest.main()
