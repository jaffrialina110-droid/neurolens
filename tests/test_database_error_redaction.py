"""Ensure database helper errors do not disclose SQLite internals."""

import ast
import sqlite3
import unittest
from pathlib import Path


class DatabaseErrorRedactionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        app_path = Path(__file__).resolve().parents[1] / "app.py"
        tree = ast.parse(app_path.read_text(encoding="utf-8"))
        cls.function = next(
            node for node in tree.body
            if isinstance(node, ast.FunctionDef) and node.name == "db_execute"
        )

    def test_connection_failure_returns_generic_error_without_leaking_details(self):
        messages = []

        def fail_connection():
            raise sqlite3.OperationalError("disk path /private/data.db is locked")

        streamlit = type(
            "StreamlitStub", (), {"error": staticmethod(messages.append)}
        )()
        module = ast.Module(body=[self.function], type_ignores=[])
        ast.fix_missing_locations(module)
        namespace = {
            "sqlite3": sqlite3,
            "get_local_db": fail_connection,
            "st": streamlit,
        }
        exec(compile(module, str(Path(__file__).resolve()), "exec"), namespace)

        result = namespace["db_execute"]("UPDATE users SET active = 0", ())

        self.assertFalse(result)
        self.assertEqual(
            messages,
            ["Database operation failed. Please try again."],
        )
        self.assertNotIn("private/data.db", messages[0])

    def test_query_failure_closes_connection_and_returns_generic_error(self):
        messages = []

        class FailingConnection:
            closed = False

            def execute(self, query, values):
                raise sqlite3.OperationalError("sensitive SQL detail")

            def close(self):
                self.closed = True

        connection = FailingConnection()
        streamlit = type(
            "StreamlitStub", (), {"error": staticmethod(messages.append)}
        )()
        module = ast.Module(body=[self.function], type_ignores=[])
        ast.fix_missing_locations(module)
        namespace = {
            "sqlite3": sqlite3,
            "get_local_db": lambda: connection,
            "st": streamlit,
        }
        exec(compile(module, str(Path(__file__).resolve()), "exec"), namespace)

        result = namespace["db_execute"]("UPDATE users SET active = 0", ())

        self.assertFalse(result)
        self.assertTrue(connection.closed)
        self.assertEqual(
            messages,
            ["Database operation failed. Please try again."],
        )


if __name__ == "__main__":
    unittest.main()
