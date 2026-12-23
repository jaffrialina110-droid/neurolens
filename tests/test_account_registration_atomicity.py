"""Atomic account-registration regression tests."""

import ast
import sqlite3
import unittest
from datetime import datetime
from pathlib import Path


class ConnectionProxy:
    def __init__(self, connection):
        self.connection = connection

    def execute(self, query, values=()):
        return self.connection.execute(query, values)

    def commit(self):
        return self.connection.commit()

    def rollback(self):
        return self.connection.rollback()

    def close(self):
        # Keep the in-memory database available for post-call assertions.
        return None


class RegistrationAtomicityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        app_path = Path(__file__).resolve().parents[1] / "app.py"
        tree = ast.parse(app_path.read_text(encoding="utf-8"))
        cls.function = next(
            node for node in tree.body
            if isinstance(node, ast.FunctionDef)
            and node.name == "register_user"
        )
        cls.app_path = app_path

    def build(self):
        connection = sqlite3.connect(":memory:")
        connection.execute("""
            CREATE TABLE users (
                id TEXT PRIMARY KEY,
                username TEXT UNIQUE NOT NULL,
                email TEXT UNIQUE NOT NULL,
                password_hash TEXT NOT NULL,
                password_salt TEXT NOT NULL,
                display_name TEXT NOT NULL,
                role TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
        """)
        connection.execute("""
            CREATE TABLE user_settings (
                user_id TEXT PRIMARY KEY,
                language TEXT,
                created_at TEXT NOT NULL,
                FOREIGN KEY(user_id) REFERENCES users(id)
            )
        """)
        connection.execute("""
            CREATE TABLE audit_logs (
                id TEXT PRIMARY KEY,
                user_id TEXT,
                action TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
        """)
        connection.commit()
        proxy = ConnectionProxy(connection)
        token_counter = iter(range(1, 10))

        def db_fetch_one(query, values):
            row = connection.execute(query, values).fetchone()
            return {"id": row[0]} if row else None

        namespace = {
            "valid_email": lambda value: "@" in value and "." in value,
            "valid_password": lambda value: len(value) >= 10,
            "db_fetch_one": db_fetch_one,
            "secrets": type("Secrets", (), {
                "token_hex": staticmethod(lambda n: f"user-{next(token_counter)}")
            }),
            "hash_secret": lambda password: ("salt", "hashed"),
            "datetime": datetime,
            "get_local_db": lambda: proxy,
            "sqlite3": sqlite3,
        }
        module = ast.Module(body=[self.function], type_ignores=[])
        ast.fix_missing_locations(module)
        exec(compile(module, str(self.app_path), "exec"), namespace)
        return namespace["register_user"], connection

    def register(self, function):
        return function(
            "ayna_user",
            "ayna@example.com",
            "SecurePass123",
            "Ayna Jaffri",
        )

    def assert_no_partial_account(self, connection):
        self.assertEqual(
            connection.execute("SELECT COUNT(*) FROM users").fetchone()[0], 0
        )
        self.assertEqual(
            connection.execute("SELECT COUNT(*) FROM user_settings").fetchone()[0], 0
        )
        self.assertEqual(
            connection.execute("SELECT COUNT(*) FROM audit_logs").fetchone()[0], 0
        )

    def test_settings_insert_failure_rolls_back_user(self):
        function, connection = self.build()
        connection.execute("""
            CREATE TRIGGER fail_settings BEFORE INSERT ON user_settings
            BEGIN SELECT RAISE(ABORT, 'settings unavailable'); END
        """)
        connection.commit()

        self.assertEqual(
            self.register(function),
            (False, "Account could not be created.")
        )
        self.assert_no_partial_account(connection)

    def test_audit_insert_failure_rolls_back_user_and_settings(self):
        function, connection = self.build()
        connection.execute("""
            CREATE TRIGGER fail_audit BEFORE INSERT ON audit_logs
            BEGIN SELECT RAISE(ABORT, 'audit unavailable'); END
        """)
        connection.commit()

        self.assertEqual(
            self.register(function),
            (False, "Account could not be created.")
        )
        self.assert_no_partial_account(connection)

    def test_success_commits_user_settings_and_audit_together(self):
        function, connection = self.build()

        self.assertEqual(
            self.register(function),
            (True, "Account created successfully.")
        )
        self.assertEqual(
            connection.execute("SELECT COUNT(*) FROM users").fetchone()[0], 1
        )
        self.assertEqual(
            connection.execute("SELECT COUNT(*) FROM user_settings").fetchone()[0], 1
        )
        self.assertEqual(
            connection.execute(
                "SELECT action FROM audit_logs"
            ).fetchone()[0],
            "account_created",
        )


if __name__ == "__main__":
    unittest.main()
