"""SQLite compatibility tests using the production staff-table declarations.

The canonical users table stores account IDs as TEXT. The staff tables
currently use INTEGER affinity for user references and declare no foreign
keys. These tests preserve coverage of SQLite's actual affinity/join behavior
without implying that the schema enforces referential integrity.
"""

import sqlite3
import unittest


class StaffTextUserIdCompatibilityTests(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.db.execute("""
            CREATE TABLE users (
                id TEXT PRIMARY KEY,
                email TEXT NOT NULL,
                active INTEGER NOT NULL DEFAULT 1
            )
        """)
        # Keep all declarations aligned with initialize_staff_tables().
        self.db.executescript("""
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
        """)

    def tearDown(self):
        self.db.close()

    def test_non_numeric_text_account_id_survives_staff_assignment_and_join(self):
        user_id = "usr_a1b2c3d4"
        self.db.execute(
            "INSERT INTO users (id, email, active) VALUES (?, ?, 1)",
            (user_id, "researcher@example.test"),
        )
        self.db.execute(
            """INSERT INTO staff_members (user_id, role, status, created_at)
            VALUES (?, 'Researcher', 'active', 'now')""",
            (user_id,),
        )

        row = self.db.execute(
            """SELECT staff_members.user_id, users.email
            FROM staff_members
            JOIN users ON users.id = staff_members.user_id
            WHERE staff_members.user_id = ? AND users.active = 1""",
            (user_id,),
        ).fetchone()

        self.assertEqual(row, (user_id, "researcher@example.test"))
        self.assertEqual(
            self.db.execute(
                "SELECT typeof(user_id) FROM staff_members"
            ).fetchone(),
            ("text",),
        )

    def test_text_ids_scope_task_assignment_and_creator(self):
        assigned_user = "usr_assigned_01"
        creator_user = "usr_creator_02"
        self.db.executemany(
            "INSERT INTO users (id, email) VALUES (?, ?)",
            [
                (assigned_user, "assigned@example.test"),
                (creator_user, "creator@example.test"),
            ],
        )
        self.db.execute(
            """INSERT INTO staff_tasks
            (title, assigned_to, created_by, created_at, updated_at)
            VALUES (?, ?, ?, 'now', 'now')""",
            ("Review study", assigned_user, creator_user),
        )

        own_tasks = self.db.execute(
            "SELECT title FROM staff_tasks WHERE assigned_to = ?",
            (assigned_user,),
        ).fetchall()
        other_tasks = self.db.execute(
            "SELECT title FROM staff_tasks WHERE assigned_to = ?",
            (creator_user,),
        ).fetchall()
        stored_types = self.db.execute(
            "SELECT typeof(assigned_to), typeof(created_by) FROM staff_tasks"
        ).fetchone()

        self.assertEqual(own_tasks, [("Review study",)])
        self.assertEqual(other_tasks, [])
        self.assertEqual(stored_types, ("text", "text"))

    def test_research_project_creator_text_id_is_preserved(self):
        creator_user = "usr_project_owner_03"
        self.db.execute(
            "INSERT INTO users (id, email) VALUES (?, ?)",
            (creator_user, "owner@example.test"),
        )
        self.db.execute(
            """INSERT INTO research_projects
            (title, created_by, created_at)
            VALUES (?, ?, 'now')""",
            ("Cognition study", creator_user),
        )

        row = self.db.execute(
            """SELECT research_projects.created_by, users.email
            FROM research_projects
            JOIN users ON users.id = research_projects.created_by
            WHERE research_projects.title = ?""",
            ("Cognition study",),
        ).fetchone()

        self.assertEqual(row, (creator_user, "owner@example.test"))
        self.assertEqual(
            self.db.execute(
                "SELECT typeof(created_by) FROM research_projects"
            ).fetchone(),
            ("text",),
        )

    def test_numeric_string_account_id_remains_queryable(self):
        user_id = "10042"
        self.db.execute(
            "INSERT INTO users (id, email) VALUES (?, ?)",
            (user_id, "numeric@example.test"),
        )
        self.db.execute(
            """INSERT INTO staff_members (user_id, role, created_at)
            VALUES (?, 'Moderator', 'now')""",
            (user_id,),
        )

        row = self.db.execute(
            "SELECT user_id, typeof(user_id) FROM staff_members"
        ).fetchone()
        self.assertEqual(row, (10042, "integer"))
        self.assertEqual(
            self.db.execute(
                "SELECT email FROM users JOIN staff_members "
                "ON users.id = staff_members.user_id WHERE users.id = ?",
                (user_id,),
            ).fetchone(),
            ("numeric@example.test",),
        )


if __name__ == "__main__":
    unittest.main()
