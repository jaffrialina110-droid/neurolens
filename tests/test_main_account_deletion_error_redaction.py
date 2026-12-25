"""Ensure account-deletion UI does not surface raw service exceptions."""

import ast
import unittest
from pathlib import Path


class MainAccountDeletionErrorRedactionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        source = (
            Path(__file__).resolve().parents[1]
            / "modules"
            / "main_account_deletion.py"
        ).read_text(encoding="utf-8")
        cls.function = next(
            node for node in ast.parse(source).body
            if isinstance(node, ast.FunctionDef)
            and node.name == "render_main_account_deletion"
        )

    def test_database_and_service_operations_are_inside_error_boundaries(self):
        protected_calls = {
            "init_main_account_deletion",
            "get_main_deletion_request",
            "cancel_main_account_deletion",
            "request_main_account_deletion",
        }
        protected_nodes = [
            node for node in ast.walk(self.function)
            if isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id in protected_calls
        ]
        self.assertEqual(len(protected_nodes), len(protected_calls))
        try_nodes = [
            node for node in ast.walk(self.function)
            if isinstance(node, ast.Try)
            and any(
                isinstance(handler.type, ast.Name)
                and handler.type.id == "Exception"
                for handler in node.handlers
            )
        ]
        self.assertGreaterEqual(len(try_nodes), 3)
        for call in protected_nodes:
            self.assertTrue(
                any(
                    call in list(ast.walk(try_node))
                    and any(
                        call in list(ast.walk(statement))
                        for statement in try_node.body
                    )
                    for try_node in try_nodes
                ),
                f"{call.func.id} is not protected by a generic exception handler",
            )

    def test_ui_errors_are_fixed_messages_not_exception_details(self):
        error_calls = [
            node for node in ast.walk(self.function)
            if isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and isinstance(node.func.value, ast.Name)
            and node.func.value.id == "st"
            and node.func.attr in {"error", "warning", "info"}
        ]
        self.assertTrue(error_calls)
        for call in error_calls:
            if call.func.attr == "error":
                self.assertTrue(call.args)
                self.assertIsInstance(call.args[0], ast.Constant)
                self.assertIsInstance(call.args[0].value, str)

    def test_raw_exception_values_are_not_rendered(self):
        rendered_names = {"error", "warning", "info", "write", "exception", "code"}
        for node in ast.walk(self.function):
            if (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Attribute)
                and node.func.attr in rendered_names
            ):
                rendered = ast.dump(node)
                self.assertNotIn("exc", rendered.lower())
                self.assertNotIn("exception", rendered.lower())


if __name__ == "__main__":
    unittest.main()
