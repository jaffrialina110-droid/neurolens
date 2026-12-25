"""Disposable-only SQLite table-rebuild migration prototype tests.

No production migration entry point is provided by this module.
"""

import sqlite3
import unittest


def rebuild_ayna_relationship_tables_for_test(connection):
    """Rebuild legacy Ayna tables with database-enforced owner integrity."""
    if connection.in_transaction:
        raise RuntimeError("Migration requires a connection with no active transaction")
    foreign_keys_enabled = connection.execute(
        "PRAGMA foreign_keys"
    ).fetchone()[0]
    if foreign_keys_enabled != 1:
        raise RuntimeError("Migration requires SQLite foreign-key enforcement")
    # This disposable prototype snapshots only main-schema objects. Refuse
    # connections whose TEMP schema or attached databases could carry
    # dependencies that the rebuild does not preserve.
    attached_databases = [
        row[1] for row in connection.execute("PRAGMA database_list")
        if row[1] not in ("main", "temp")
    ]
    if attached_databases:
        raise RuntimeError(
            "Migration prototype refuses attached databases: "
            + ", ".join(attached_databases)
        )
    temp_dependencies = connection.execute("""
        SELECT type, name FROM sqlite_temp_master
        WHERE type IN ('trigger', 'view')
        ORDER BY type, name
    """).fetchall()
    if temp_dependencies:
        raise RuntimeError(
            "Migration prototype refuses TEMP triggers or views"
        )
    legacy_alter_table = connection.execute(
        "PRAGMA legacy_alter_table"
    ).fetchone()[0]
    # SQLite can rewrite inbound FK targets to the temporary parent name when
    # legacy_alter_table is enabled. Disable it for the rebuild, then restore it.
    connection.execute("PRAGMA legacy_alter_table = OFF")
    connection.execute("PRAGMA foreign_keys = OFF")
    try:
        connection.execute("BEGIN IMMEDIATE")
        preflight = {
            "orphan_conversation_users": """
                SELECT COUNT(*) FROM ai_conversations c
                LEFT JOIN users u ON u.id = c.user_id WHERE u.id IS NULL
            """,
            "orphan_message_conversations": """
                SELECT COUNT(*) FROM ai_messages m
                LEFT JOIN ai_conversations c ON c.id = m.conversation_id
                WHERE c.id IS NULL
            """,
            "orphan_message_users": """
                SELECT COUNT(*) FROM ai_messages m
                LEFT JOIN users u ON u.id = m.user_id WHERE u.id IS NULL
            """,
            "message_owner_mismatches": """
                SELECT COUNT(*) FROM ai_messages m
                JOIN ai_conversations c ON c.id = m.conversation_id
                WHERE m.user_id IS NOT c.user_id
            """,
        }
        if any(connection.execute(sql).fetchone()[0] for sql in preflight.values()):
            raise ValueError("Ayna relationship preflight failed")

        preserved_indexes = connection.execute("""
            SELECT sql FROM sqlite_master
            WHERE type = 'index'
              AND tbl_name IN ('ai_conversations', 'ai_messages')
              AND sql IS NOT NULL
            ORDER BY name
        """).fetchall()
        preserved_triggers = connection.execute("""
            SELECT name, sql FROM sqlite_master
            WHERE type = 'trigger' AND sql IS NOT NULL
            ORDER BY name
        """).fetchall()
        preserved_views = connection.execute("""
            SELECT name, sql FROM sqlite_master
            WHERE type = 'view' AND sql IS NOT NULL
            ORDER BY name
        """).fetchall()

        # Triggers attached to other tables may still read or write the tables
        # being rebuilt. Drop all triggers transactionally, then restore them
        # after the replacement tables and dependent views are back in place.
        for trigger_name, _ in preserved_triggers:
            quoted_name = '"' + trigger_name.replace('"', '""') + '"'
            connection.execute(f"DROP TRIGGER {quoted_name}")

        # SQLite may reject DROP TABLE while a view references the table.
        # Temporarily drop views inside the same transaction and restore them
        # only after the replacement tables have their final names.
        for view_name, _ in preserved_views:
            quoted_name = '"' + view_name.replace('"', '""') + '"'
            connection.execute(f"DROP VIEW {quoted_name}")

        statements = [
            """CREATE TABLE ai_conversations_new (
                id TEXT PRIMARY KEY, user_id TEXT NOT NULL, title TEXT,
                created_at TEXT NOT NULL, updated_at TEXT NOT NULL,
                UNIQUE (id, user_id),
                FOREIGN KEY (user_id) REFERENCES users(id)
            )""",
            """INSERT INTO ai_conversations_new
                (id, user_id, title, created_at, updated_at)
                SELECT id, user_id, title, created_at, updated_at
                FROM ai_conversations""",
            """CREATE TABLE ai_messages_new (
                id TEXT PRIMARY KEY, conversation_id TEXT NOT NULL,
                user_id TEXT NOT NULL, role TEXT NOT NULL,
                content TEXT NOT NULL, created_at TEXT NOT NULL,
                FOREIGN KEY (conversation_id, user_id)
                    REFERENCES ai_conversations(id, user_id),
                FOREIGN KEY (user_id) REFERENCES users(id)
            )""",
            """INSERT INTO ai_messages_new
                (id, conversation_id, user_id, role, content, created_at)
                SELECT id, conversation_id, user_id, role, content, created_at
                FROM ai_messages""",
            "DROP TABLE ai_messages",
            "DROP TABLE ai_conversations",
            "ALTER TABLE ai_conversations_new RENAME TO ai_conversations",
            "ALTER TABLE ai_messages_new RENAME TO ai_messages",
        ]
        for statement in statements:
            connection.execute(statement)
        for (statement,) in preserved_indexes:
            connection.execute(statement)
        for _, view_sql in preserved_views:
            connection.execute(view_sql)
        for _, trigger_sql in preserved_triggers:
            connection.execute(trigger_sql)

        violations = connection.execute("PRAGMA foreign_key_check").fetchall()
        if violations:
            raise sqlite3.IntegrityError(
                f"Foreign-key violations during rebuild: {violations}"
            )
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.execute(
            "PRAGMA foreign_keys = " + ("ON" if foreign_keys_enabled else "OFF")
        )
        connection.execute(
            "PRAGMA legacy_alter_table = "
            + ("ON" if legacy_alter_table else "OFF")
        )
        if connection.execute("PRAGMA foreign_keys").fetchone()[0] != foreign_keys_enabled:
            raise RuntimeError("SQLite foreign-key enforcement state was not restored")
        if connection.execute("PRAGMA legacy_alter_table").fetchone()[0] != legacy_alter_table:
            raise RuntimeError("SQLite legacy-alter-table state was not restored")


class AynaSQLiteRebuildPrototypeTests(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.db.execute("PRAGMA foreign_keys = ON")
        self.db.executescript("""
            CREATE TABLE users (id TEXT PRIMARY KEY);
            CREATE TABLE ai_conversations (
                id TEXT PRIMARY KEY, user_id TEXT NOT NULL,
                title TEXT, created_at TEXT NOT NULL, updated_at TEXT NOT NULL
            );
            CREATE TABLE ai_messages (
                id TEXT PRIMARY KEY, conversation_id TEXT NOT NULL,
                user_id TEXT NOT NULL, role TEXT NOT NULL,
                content TEXT NOT NULL, created_at TEXT NOT NULL,
                FOREIGN KEY(conversation_id) REFERENCES ai_conversations(id),
                FOREIGN KEY(user_id) REFERENCES users(id)
            );
            CREATE INDEX idx_ai_messages_conversation_created_id
              ON ai_messages(conversation_id, created_at DESC, id DESC);
            CREATE INDEX idx_ayna_test_conversation_owner
              ON ai_conversations(user_id);
            CREATE TRIGGER ayna_message_insert_audit
            AFTER INSERT ON ai_messages
            BEGIN
              INSERT INTO migration_test_log(message_id) VALUES (NEW.id);
            END;
            CREATE TABLE migration_test_log (message_id TEXT);
            CREATE TABLE message_notes (
                id TEXT PRIMARY KEY,
                message_id TEXT NOT NULL REFERENCES ai_messages(id),
                note TEXT NOT NULL
            );
            CREATE TABLE unrelated_settings (
                setting_key TEXT PRIMARY KEY,
                setting_value TEXT NOT NULL
            );
            CREATE VIEW v_ayna_message_summary AS
                SELECT id, conversation_id, user_id FROM ai_messages;
            CREATE VIEW v_ayna_message_owner AS
                SELECT id, user_id FROM v_ayna_message_summary;
            CREATE TRIGGER note_lookup_message
            AFTER INSERT ON message_notes
            BEGIN
              INSERT INTO migration_test_log(message_id)
              SELECT id FROM ai_messages WHERE id = NEW.message_id;
            END;
            INSERT INTO users VALUES ('u1'), ('u2');
            INSERT INTO ai_conversations
              VALUES ('c1', 'u1', 'Title', 'created', 'updated');
            INSERT INTO ai_messages
              VALUES ('m1', 'c1', 'u1', 'user', 'hello', 'created');
            INSERT INTO message_notes VALUES ('n1', 'm1', 'keep this note');
            INSERT INTO unrelated_settings VALUES ('theme', 'dark');
        """)

    def tearDown(self):
        self.db.close()

    def test_rebuild_preserves_rows_indexes_and_triggers(self):
        rebuild_ayna_relationship_tables_for_test(self.db)
        self.assertEqual(
            self.db.execute("SELECT id, user_id FROM ai_conversations").fetchall(),
            [('c1', 'u1')],
        )
        self.assertEqual(
            self.db.execute("SELECT id, content FROM ai_messages").fetchall(),
            [('m1', 'hello')],
        )
        self.assertEqual(
            self.db.execute("SELECT message_id, note FROM message_notes").fetchall(),
            [('m1', 'keep this note')],
        )
        # Rebuilding the parent table must not redirect inbound foreign keys
        # to a temporary table name or silently detach the child relationship.
        note_foreign_keys = self.db.execute(
            "PRAGMA foreign_key_list(message_notes)"
        ).fetchall()
        self.assertTrue(any(
            row[2] == "ai_messages" and row[3] == "message_id"
            and row[4] == "id"
            for row in note_foreign_keys
        ), note_foreign_keys)
        self.assertEqual(
            self.db.execute("SELECT setting_key, setting_value FROM unrelated_settings").fetchall(),
            [('theme', 'dark')],
        )
        self.assertEqual(
            self.db.execute("SELECT id, conversation_id, user_id FROM v_ayna_message_summary").fetchall(),
            [('m1', 'c1', 'u1')],
        )
        self.assertEqual(
            self.db.execute("SELECT id, user_id FROM v_ayna_message_owner").fetchall(),
            [('m1', 'u1')],
        )
        indexes = {
            row[0] for row in self.db.execute(
                "SELECT name FROM sqlite_master WHERE type='index'"
            )
        }
        self.assertIn("idx_ai_messages_conversation_created_id", indexes)
        self.assertIn("idx_ayna_test_conversation_owner", indexes)
        triggers = {
            row[0] for row in self.db.execute(
                "SELECT name FROM sqlite_master WHERE type='trigger'"
            )
        }
        self.assertIn("ayna_message_insert_audit", triggers)
        self.db.execute("DELETE FROM migration_test_log")
        self.db.execute(
            "INSERT INTO ai_messages VALUES "
            "('m2', 'c1', 'u1', 'assistant', 'reply', 'later')"
        )
        self.assertEqual(
            self.db.execute("SELECT message_id FROM migration_test_log").fetchall(),
            [('m2',)],
        )
        # An external trigger on a child table must remain usable after rebuild.
        self.db.execute("INSERT INTO message_notes VALUES ('n2', 'm1', 'trigger check')")
        self.assertEqual(
            self.db.execute("SELECT message_id FROM migration_test_log ORDER BY rowid").fetchall(),
            [('m2',), ('m1',)],
        )
        self.assertEqual(self.db.execute("PRAGMA foreign_keys").fetchone()[0], 1)
        self.assertEqual(self.db.execute("PRAGMA foreign_key_check").fetchall(), [])

    def test_rebuild_rejects_null_message_owner_mismatch(self):
        self.db.execute("PRAGMA foreign_keys = OFF")
        self.db.execute("DROP TABLE ai_messages")
        self.db.execute("""
            CREATE TABLE ai_messages (
                id TEXT PRIMARY KEY, conversation_id TEXT,
                user_id TEXT, role TEXT, content TEXT, created_at TEXT
            )
        """)
        self.db.execute(
            "INSERT INTO ai_messages VALUES (?, ?, ?, ?, ?, ?)",
            ("m-null-owner", "c1", None, "user", "legacy", "created"),
        )
        self.db.commit()
        self.db.execute("PRAGMA foreign_keys = ON")
        with self.assertRaisesRegex(ValueError, "preflight failed"):
            rebuild_ayna_relationship_tables_for_test(self.db)
        self.assertEqual(
            self.db.execute(
                "SELECT user_id FROM ai_messages WHERE id='m-null-owner'"
            ).fetchone(),
            (None,),
        )
        self.assertEqual(self.db.execute("PRAGMA foreign_keys").fetchone()[0], 1)

    def test_rebuild_refuses_active_transaction_without_committing_it(self):
        self.db.execute(
            "INSERT INTO unrelated_settings VALUES ('pending', 'uncommitted')"
        )
        with self.assertRaisesRegex(RuntimeError, "no active transaction"):
            rebuild_ayna_relationship_tables_for_test(self.db)
        self.assertTrue(self.db.in_transaction)
        self.db.rollback()
        self.assertEqual(
            self.db.execute(
                "SELECT COUNT(*) FROM unrelated_settings WHERE setting_key='pending'"
            ).fetchone()[0],
            0,
        )
        self.assertEqual(self.db.execute("PRAGMA foreign_keys").fetchone()[0], 1)

    def test_rebuild_preserves_inbound_foreign_keys_with_legacy_alter_table(self):
        self.db.execute("PRAGMA legacy_alter_table = ON")
        self.assertEqual(
            self.db.execute("PRAGMA legacy_alter_table").fetchone()[0], 1
        )
        rebuild_ayna_relationship_tables_for_test(self.db)
        foreign_keys = self.db.execute(
            "PRAGMA foreign_key_list(message_notes)"
        ).fetchall()
        self.assertTrue(any(
            row[2] == "ai_messages" and row[3] == "message_id"
            and row[4] == "id"
            for row in foreign_keys
        ), foreign_keys)
        self.assertEqual(
            self.db.execute("PRAGMA legacy_alter_table").fetchone()[0], 1
        )
        self.assertEqual(self.db.execute("PRAGMA foreign_key_check").fetchall(), [])

    def test_rebuild_fails_cleanly_when_another_connection_holds_write_lock(self):
        import os
        import tempfile

        handle, path = tempfile.mkstemp(suffix=".sqlite3")
        os.close(handle)
        locker = None
        contender = None
        try:
            destination = sqlite3.connect(path)
            try:
                self.db.backup(destination)
            finally:
                destination.close()
            locker = sqlite3.connect(path, timeout=0.05)
            contender = sqlite3.connect(path, timeout=0.05)
            contender.execute("PRAGMA foreign_keys = ON")
            locker.execute("BEGIN IMMEDIATE")
            with self.assertRaises(sqlite3.OperationalError):
                rebuild_ayna_relationship_tables_for_test(contender)
            self.assertEqual(
                contender.execute("PRAGMA foreign_keys").fetchone()[0], 1
            )
            self.assertEqual(
                contender.execute("PRAGMA legacy_alter_table").fetchone()[0], 0
            )
            self.assertEqual(
                contender.execute(
                    "SELECT id FROM ai_conversations WHERE id='c1'"
                ).fetchone(),
                ("c1",),
            )
            locker.rollback()
        finally:
            if contender is not None:
                contender.close()
            if locker is not None:
                locker.close()
            os.unlink(path)

    def test_rebuild_refuses_temp_triggers_and_views_before_mutation(self):
        self.db.execute("""
            CREATE TEMP TRIGGER temp_message_audit
            AFTER INSERT ON main.ai_messages
            BEGIN SELECT 1; END
        """)
        with self.assertRaisesRegex(RuntimeError, "TEMP triggers or views"):
            rebuild_ayna_relationship_tables_for_test(self.db)
        self.assertIsNotNone(self.db.execute(
            "SELECT 1 FROM sqlite_temp_master "
            "WHERE type='trigger' AND name='temp_message_audit'"
        ).fetchone())
        self.assertEqual(
            self.db.execute("SELECT id FROM ai_messages").fetchall(),
            [('m1',)],
        )
        self.assertEqual(self.db.execute("PRAGMA foreign_keys").fetchone()[0], 1)

    def test_rebuild_refuses_temp_views_before_mutation(self):
        self.db.execute("""
            CREATE TEMP VIEW temp_message_summary AS
            SELECT id, user_id FROM main.ai_messages
        """)
        with self.assertRaisesRegex(RuntimeError, "TEMP triggers or views"):
            rebuild_ayna_relationship_tables_for_test(self.db)
        self.assertIsNotNone(self.db.execute(
            "SELECT 1 FROM sqlite_temp_master "
            "WHERE type='view' AND name='temp_message_summary'"
        ).fetchone())
        self.assertEqual(
            self.db.execute("SELECT id FROM ai_messages").fetchall(),
            [('m1',)],
        )
        self.assertEqual(self.db.execute("PRAGMA foreign_keys").fetchone()[0], 1)

    def test_rebuild_refuses_attached_database_before_mutation(self):
        self.db.execute("ATTACH DATABASE ':memory:' AS auxiliary")
        try:
            with self.assertRaisesRegex(RuntimeError, "attached databases"):
                rebuild_ayna_relationship_tables_for_test(self.db)
            self.assertEqual(
                self.db.execute("SELECT id FROM ai_conversations").fetchall(),
                [('c1',)],
            )
            self.assertEqual(self.db.execute("PRAGMA foreign_keys").fetchone()[0], 1)
        finally:
            self.db.execute("DETACH DATABASE auxiliary")

    def test_rebuild_requires_foreign_keys_enabled(self):
        self.db.commit()
        self.db.execute("PRAGMA foreign_keys = OFF")
        with self.assertRaisesRegex(RuntimeError, "foreign-key enforcement"):
            rebuild_ayna_relationship_tables_for_test(self.db)
        self.assertEqual(self.db.execute("PRAGMA foreign_keys").fetchone()[0], 0)

    def test_owner_mismatch_aborts_without_changing_original_tables(self):
        self.db.execute(
            "INSERT INTO ai_messages VALUES "
            "('m-bad', 'c1', 'u2', 'user', 'bad', 'later')"
        )
        self.db.commit()
        with self.assertRaisesRegex(ValueError, "preflight failed"):
            rebuild_ayna_relationship_tables_for_test(self.db)
        self.assertEqual(
            self.db.execute("SELECT COUNT(*) FROM ai_messages").fetchone()[0],
            2,
        )
        self.assertIsNotNone(self.db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='ai_conversations'"
        ).fetchone())
        self.assertEqual(self.db.execute("PRAGMA foreign_keys").fetchone()[0], 1)

    def test_rebuild_failure_during_index_restore_rolls_back_all_ddl(self):
        target_index = "idx_ayna_test_conversation_owner"

        def deny_index_restore(action, arg1, arg2, database, trigger):
            if action == sqlite3.SQLITE_CREATE_INDEX and arg1 == target_index:
                return sqlite3.SQLITE_DENY
            return sqlite3.SQLITE_OK

        self.db.set_authorizer(deny_index_restore)
        try:
            with self.assertRaises(sqlite3.DatabaseError):
                rebuild_ayna_relationship_tables_for_test(self.db)
        finally:
            self.db.set_authorizer(None)

        tables = {
            row[0] for row in self.db.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            )
        }
        self.assertIn("ai_conversations", tables)
        self.assertIn("ai_messages", tables)
        self.assertNotIn("ai_conversations_new", tables)
        self.assertNotIn("ai_messages_new", tables)
        self.assertEqual(
            self.db.execute("SELECT id FROM ai_messages").fetchall(),
            [('m1',)],
        )
        self.assertEqual(self.db.execute("PRAGMA foreign_keys").fetchone()[0], 1)

    def test_rebuilt_database_rejects_cross_owner_message(self):
        rebuild_ayna_relationship_tables_for_test(self.db)
        with self.assertRaises(sqlite3.IntegrityError):
            self.db.execute(
                "INSERT INTO ai_messages VALUES "
                "('m-cross', 'c1', 'u2', 'user', 'no', 'later')"
            )


if __name__ == "__main__":
    unittest.main()
