"""Tests for TEXT account identifiers in staff schemas and legacy compatibility."""
import ast
import os
import sqlite3
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
APP_SOURCE = (ROOT / "app.py").read_text(encoding="utf-8")


def extract_initializer():
    tree = ast.parse(APP_SOURCE, filename="app.py")
    selected = [
        node for node in tree.body
        if isinstance(node, ast.FunctionDef)
        and node.name == "initialize_staff_tables"
    ]
    if len(selected) != 1:
        raise AssertionError("Expected exactly one initialize_staff_tables function")
    module = ast.Module(body=selected, type_ignores=[])
    ast.fix_missing_locations(module)
    return compile(module, "app.py", "exec")


class StaffIdentitySchemaTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.database = os.path.join(self.temp_dir.name, "staff.sqlite3")

        def connect():
            connection = sqlite3.connect(self.database)
            connection.row_factory = sqlite3.Row
            return connection

        def db_execute(query, values=()):
            connection = connect()
            try:
                connection.execute(query, values)
                connection.commit()
                return True
            except sqlite3.Error:
                connection.rollback()
                return False
            finally:
                connection.close()

        def db_fetch_all(query, values=()):
            connection = connect()
            try:
                return [
                    dict(row)
                    for row in connection.execute(query, values).fetchall()
                ]
            finally:
                connection.close()

        self.namespace = {
            "db_execute": db_execute,
            "db_fetch_all": db_fetch_all,
        }
        exec(extract_initializer(), self.namespace)

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_new_staff_tables_use_text_for_all_user_identity_columns(self):
        self.namespace["initialize_staff_tables"]()
        expected = {
            "staff_members": {"user_id": "TEXT"},
            "staff_tasks": {"assigned_to": "TEXT", "created_by": "TEXT"},
            "research_projects": {"created_by": "TEXT"},
        }
        for table, columns in expected.items():
            with self.subTest(table=table):
                actual = {
                    row["name"]: row["type"].upper()
                    for row in self.namespace["db_fetch_all"](
                        f"PRAGMA table_info({table})"
                    )
                }
                for column, expected_type in columns.items():
                    self.assertEqual(actual[column], expected_type)

    def test_existing_integer_affinity_tables_are_not_rebuilt_and_keep_text_ids(self):
        connection = sqlite3.connect(self.database)
        connection.executescript(
            """
            CREATE TABLE staff_members (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL UNIQUE,
                role TEXT NOT NULL,
                status TEXT DEFAULT 'active',
                created_at TEXT NOT NULL
            );
            CREATE TABLE staff_tasks (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                description TEXT DEFAULT '',
                category TEXT DEFAULT 'General',
                assigned_to INTEGER,
                status TEXT DEFAULT 'Pending',
                created_by INTEGER,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
            CREATE TABLE research_projects (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                description TEXT DEFAULT '',
                status TEXT DEFAULT 'Planning',
                created_by INTEGER,
                created_at TEXT NOT NULL
            );
            INSERT INTO staff_members (user_id, role, created_at)
            VALUES ('legacy-user-token-A', 'Researcher', '2026-01-01');
            INSERT INTO staff_tasks
                (title, assigned_to, created_by, created_at, updated_at)
            VALUES
                ('Synthetic task', 'legacy-user-token-A',
                 'legacy-user-token-B', '2026-01-01', '2026-01-01');
            INSERT INTO research_projects (title, created_by, created_at)
            VALUES ('Synthetic project', 'legacy-user-token-B', '2026-01-01');
            """
        )
        connection.commit()
        connection.close()

        self.namespace["initialize_staff_tables"]()

        staff = self.namespace["db_fetch_all"](
            "SELECT user_id, role FROM staff_members"
        )
        task = self.namespace["db_fetch_all"](
            "SELECT assigned_to, created_by FROM staff_tasks"
        )
        project = self.namespace["db_fetch_all"](
            "SELECT created_by FROM research_projects"
        )
        self.assertEqual(staff[0]["user_id"], "legacy-user-token-A")
        self.assertEqual(task[0]["assigned_to"], "legacy-user-token-A")
        self.assertEqual(task[0]["created_by"], "legacy-user-token-B")
        self.assertEqual(project[0]["created_by"], "legacy-user-token-B")

        # Existing table definitions are left intact; no implicit rebuild.
        staff_columns = self.namespace["db_fetch_all"](
            "PRAGMA table_info(staff_members)"
        )
        user_id_column = next(row for row in staff_columns if row["name"] == "user_id")
        self.assertEqual(user_id_column["type"].upper(), "INTEGER")


if __name__ == "__main__":
    unittest.main()
