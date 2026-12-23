"""Regression tests ensuring raw exception details are not printed to logs."""

import ast
import contextlib
import io
import unittest
from pathlib import Path


class ErrorLogRedactionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        source = Path(__file__).resolve().parents[1] / "app.py"
        tree = ast.parse(source.read_text(encoding="utf-8"))
        cls.functions = {
            node.name: node for node in tree.body
            if isinstance(node, ast.FunctionDef)
        }

    def _run_function(self, name, namespace):
        node = self.functions[name]
        module = ast.Module(body=[node], type_ignores=[])
        ast.fix_missing_locations(module)
        exec(compile(module, "app.py", "exec"), namespace)

    def test_optional_extension_error_details_are_not_printed(self):
        class StreamlitStub:
            def warning(self, message):
                self.message = message

        def failing_extension():
            raise RuntimeError("SECRET_DATABASE_PATH /private/data.db")

        namespace = {"st": StreamlitStub()}
        self._run_function("safe_extension_call", namespace)
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            result = namespace["safe_extension_call"](failing_extension)

        self.assertIsNone(result)
        self.assertIn("temporarily unavailable", namespace["st"].message)
        self.assertIn("details suppressed", output.getvalue())
        self.assertNotIn("SECRET_DATABASE_PATH", output.getvalue())
        self.assertNotIn("/private/data.db", output.getvalue())

    def test_initializer_error_details_are_not_printed(self):
        def failing_initializer():
            raise RuntimeError("SECRET_DATABASE_PATH /private/data.db")

        namespace = {"globals": lambda: {"initialize_database": failing_initializer}}
        self._run_function("neurolens_initialize_modules", namespace)
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            namespace["neurolens_initialize_modules"]()

        self.assertIn("details suppressed", output.getvalue())
        self.assertNotIn("SECRET_DATABASE_PATH", output.getvalue())
        self.assertNotIn("/private/data.db", output.getvalue())


if __name__ == "__main__":
    unittest.main()
