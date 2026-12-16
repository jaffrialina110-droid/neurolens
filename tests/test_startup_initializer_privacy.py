"""Ensure optional startup initializer errors never leak raw exception details."""

import ast
import contextlib
import io
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
APP_SOURCE = (ROOT / "app.py").read_text(encoding="utf-8")


def extract_initializer():
    tree = ast.parse(APP_SOURCE, filename="app.py")
    node = next(
        item for item in tree.body
        if isinstance(item, ast.FunctionDef)
        and item.name == "neurolens_initialize_modules"
    )
    module = ast.Module(body=[node], type_ignores=[])
    ast.fix_missing_locations(module)
    return compile(module, "app.py", "exec")


class StartupInitializerPrivacyTests(unittest.TestCase):
    def test_raw_exception_details_are_not_written_to_server_logs(self):
        secret = "sqlite:///private/server/path.db password_hash=synthetic-secret"
        calls = []

        def failing_initializer():
            raise RuntimeError(secret)

        def succeeding_initializer():
            calls.append("continued")

        namespace = {
            "globals": lambda: {
                "initialize_database": failing_initializer,
                "initialize_appointment_table": succeeding_initializer,
            },
        }
        exec(extract_initializer(), namespace)
        output = io.StringIO()

        with contextlib.redirect_stdout(output):
            namespace["neurolens_initialize_modules"]()

        logs = output.getvalue()
        self.assertNotIn(secret, logs)
        self.assertIn("initialize_database", logs)
        self.assertIn("initialization failed", logs)
        self.assertEqual(calls, ["continued"])

    def test_initializer_failure_does_not_stop_later_initializers(self):
        calls = []

        def failing_initializer():
            raise RuntimeError("synthetic private diagnostic")

        def later_initializer():
            calls.append("later")

        namespace = {
            "globals": lambda: {
                "initialize_database": failing_initializer,
                "initialize_appointment_table": later_initializer,
            },
        }
        exec(extract_initializer(), namespace)
        with contextlib.redirect_stdout(io.StringIO()):
            namespace["neurolens_initialize_modules"]()

        self.assertEqual(calls, ["later"])


    def test_all_available_initializers_continue_in_declared_order(self):
        calls = []

        def first_initializer():
            calls.append("database")
            raise RuntimeError("synthetic database path and secret")

        def second_initializer():
            calls.append("appointments")

        def fourth_initializer():
            calls.append("extension registry")

        namespace = {
            "globals": lambda: {
                "initialize_database": first_initializer,
                "initialize_appointment_table": second_initializer,
                "initialize_staff_tables": None,
                "initialize_extension_registry": fourth_initializer,
            },
        }
        exec(extract_initializer(), namespace)
        output = io.StringIO()

        with contextlib.redirect_stdout(output):
            namespace["neurolens_initialize_modules"]()

        self.assertEqual(
            calls,
            ["database", "appointments", "extension registry"],
        )
        logs = output.getvalue()
        self.assertIn("initialize_database", logs)
        self.assertNotIn("synthetic database path", logs)
        self.assertNotIn("secret", logs)



if __name__ == "__main__":
    unittest.main()
