import ast
import sqlite3
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
APP_TREE = ast.parse((ROOT / "app.py").read_text(encoding="utf-8"))


def extract_initialize_database(db_path):
    node = next(
        item for item in APP_TREE.body
        if isinstance(item, ast.FunctionDef)
        and item.name == "initialize_database"
    )

    def get_local_db():
        connection = sqlite3.connect(str(db_path), timeout=10)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        return connection

    namespace = {"get_local_db": get_local_db}
    exec(
        compile(ast.Module(body=[node], type_ignores=[]), "app.py", "exec"),
        namespace,
    )
    return namespace["initialize_database"]


class SessionGenerationMigrationTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db_path = Path(self.temp_dir.name) / "legacy-neurolens.sqlite3"

    def tearDown(self):
        self.temp_dir.cleanup()

    def create_legacy_database(self):
        with sqlite3.connect(self.db_path) as connection:
            connection.execute(
                """
                CREATE TABLE users (
                    id TEXT PRIMARY KEY,
                    username TEXT UNIQUE NOT NULL,
                    email TEXT UNIQUE NOT NULL,
                    password_hash TEXT NOT NULL,
                    password_salt TEXT NOT NULL,
                    display_name TEXT NOT NULL,
                    role TEXT NOT NULL DEFAULT 'user',
                    created_at TEXT NOT NULL,
                    active INTEGER NOT NULL DEFAULT 1
                )
                """
            )
            connection.execute(
                """
                INSERT INTO users (
                    id, username, email, password_hash, password_salt,
                    display_name, role, created_at, active
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    "legacy-text-id-001",
                    "alice",
                    "alice@example.test",
                    "test-hash-not-a-real-credential",
                    "test-salt",
                    "Alice",
                    "user",
                    "2026-01-01T00:00:00",
                    1,
                ),
            )

    def test_legacy_users_gain_generation_without_changing_existing_account(self):
        self.create_legacy_database()

        extract_initialize_database(self.db_path)()

        with sqlite3.connect(self.db_path) as connection:
            columns = {
                row[1]: row for row in connection.execute("PRAGMA table_info(users)")
            }
            self.assertIn("session_generation", columns)
            self.assertEqual(columns["session_generation"][2].upper(), "INTEGER")
            self.assertEqual(columns["session_generation"][4], "0")

            row = connection.execute(
                """
                SELECT id, username, email, password_hash, password_salt,
                       display_name, role, created_at, active, session_generation
                FROM users WHERE id = ?
                """,
                ("legacy-text-id-001",),
            ).fetchone()

        self.assertEqual(
            row,
            (
                "legacy-text-id-001",
                "alice",
                "alice@example.test",
                "test-hash-not-a-real-credential",
                "test-salt",
                "Alice",
                "user",
                "2026-01-01T00:00:00",
                1,
                0,
            ),
        )

    def test_session_generation_migration_is_idempotent(self):
        self.create_legacy_database()
        initialize = extract_initialize_database(self.db_path)

        initialize()
        initialize()

        with sqlite3.connect(self.db_path) as connection:
            columns = [
                row[1]
                for row in connection.execute("PRAGMA table_info(users)")
            ]
            row = connection.execute(
                "SELECT id, session_generation FROM users"
            ).fetchone()

        self.assertEqual(columns.count("session_generation"), 1)
        self.assertEqual(row, ("legacy-text-id-001", 0))

    def test_fresh_database_creates_generation_column(self):
        extract_initialize_database(self.db_path)()

        with sqlite3.connect(self.db_path) as connection:
            columns = {
                row[1] for row in connection.execute("PRAGMA table_info(users)")
            }

        self.assertIn("session_generation", columns)


if __name__ == "__main__":
    unittest.main()
