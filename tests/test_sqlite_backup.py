"""Tests for the disposable SQLite backup utility."""
import os
import sqlite3
import stat
import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path

from scripts.backup_sqlite import create_backup
from scripts.audit_sqlite_schema import inspect_database


class SQLiteBackupTests(unittest.TestCase):
    def _make_database(self, path: Path) -> None:
        connection = sqlite3.connect(path)
        connection.executescript(
            """
            PRAGMA foreign_keys = ON;
            CREATE TABLE accounts (id TEXT PRIMARY KEY, label TEXT NOT NULL);
            CREATE TABLE notes (
                id INTEGER PRIMARY KEY,
                account_id TEXT NOT NULL REFERENCES accounts(id),
                encrypted_content BLOB NOT NULL
            );
            INSERT INTO accounts VALUES ('synthetic-user', 'Synthetic account');
            INSERT INTO notes VALUES (1, 'synthetic-user', X'01020304');
            """
        )
        connection.commit()
        connection.close()

    def test_backup_supports_source_and_destination_paths_with_uri_characters(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "source ?# ü.sqlite3"
            destination = Path(directory) / "backup ?# ü.sqlite3"
            self._make_database(source)

            report = create_backup(source, destination)

            self.assertEqual(report["status"], "validated")
            self.assertEqual(report["integrity_check"], "ok")
            connection = sqlite3.connect(destination)
            try:
                self.assertEqual(
                    connection.execute("SELECT count(*) FROM accounts").fetchone()[0],
                    1,
                )
            finally:
                connection.close()


    def test_backup_file_is_private_to_current_user(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "disposable.sqlite3"
            destination = Path(directory) / "private-backup.sqlite3"
            self._make_database(source)

            create_backup(source, destination)

            if os.name == "nt":
                self.skipTest("POSIX file permission bits are not enforced on Windows")
            permissions = stat.S_IMODE(destination.stat().st_mode)
            self.assertEqual(permissions & 0o077, 0)
            self.assertEqual(permissions & 0o600, 0o600)


    def test_backup_is_consistent_and_preserves_rows(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "disposable.sqlite3"
            destination = Path(directory) / "backup.sqlite3"
            self._make_database(source)

            report = create_backup(source, destination)

            self.assertEqual(report["status"], "validated")
            self.assertEqual(report["integrity_check"], "ok")
            self.assertEqual(report["foreign_key_violations"], 0)
            connection = sqlite3.connect(destination)
            try:
                self.assertEqual(
                    connection.execute("SELECT count(*) FROM accounts").fetchone()[0],
                    1,
                )
                self.assertEqual(
                    connection.execute("SELECT encrypted_content FROM notes").fetchone()[0],
                    b"\x01\x02\x03\x04",
                )
            finally:
                connection.close()

    def test_backup_restores_to_separate_isolated_database(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "disposable.sqlite3"
            backup = Path(directory) / "backup.sqlite3"
            restored = Path(directory) / "isolated-restore.sqlite3"
            self._make_database(source)

            backup_report = create_backup(source, backup)
            restore_report = create_backup(backup, restored)

            self.assertEqual(backup_report["integrity_check"], "ok")
            self.assertEqual(restore_report["integrity_check"], "ok")
            self.assertEqual(restore_report["foreign_key_violations"], 0)
            connection = sqlite3.connect(restored)
            try:
                self.assertEqual(
                    connection.execute("SELECT label FROM accounts").fetchone()[0],
                    "Synthetic account",
                )
                self.assertEqual(
                    connection.execute("SELECT encrypted_content FROM notes").fetchone()[0],
                    b"\x01\x02\x03\x04",
                )
            finally:
                connection.close()
            self.assertNotEqual(source, restored)
            self.assertNotEqual(backup, restored)


    def test_backup_preserves_schema_objects_and_database_version_markers(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "disposable.sqlite3"
            destination = Path(directory) / "backup.sqlite3"
            connection = sqlite3.connect(source)
            connection.executescript(
                """
                PRAGMA user_version = 12;
                PRAGMA application_id = 1313167180;
                CREATE TABLE accounts (
                    id INTEGER PRIMARY KEY,
                    name TEXT NOT NULL,
                    name_length INTEGER GENERATED ALWAYS AS (length(name)) STORED
                );
                CREATE INDEX accounts_name_idx ON accounts(name);
                CREATE VIEW account_names AS SELECT id, name FROM accounts;
                CREATE TRIGGER accounts_name_guard
                BEFORE UPDATE OF name ON accounts
                BEGIN
                    SELECT CASE WHEN NEW.name = '' THEN RAISE(ABORT, 'empty name') END;
                END;
                INSERT INTO accounts(name) VALUES ('Synthetic');
                """
            )
            connection.commit()
            connection.close()

            report = create_backup(source, destination)
            self.assertEqual(report["integrity_check"], "ok")

            restored = sqlite3.connect(destination)
            try:
                self.assertEqual(restored.execute("PRAGMA user_version").fetchone()[0], 12)
                self.assertEqual(
                    restored.execute("PRAGMA application_id").fetchone()[0],
                    1313167180,
                )
                self.assertEqual(
                    restored.execute(
                        "SELECT name, name_length FROM accounts"
                    ).fetchone(),
                    ("Synthetic", 9),
                )
                self.assertEqual(
                    restored.execute("SELECT name FROM account_names").fetchone()[0],
                    "Synthetic",
                )
                schema_names = {
                    row[0]
                    for row in restored.execute(
                        "SELECT name FROM sqlite_master "
                        "WHERE name IN ('accounts_name_idx', 'accounts_name_guard', 'account_names')"
                    )
                }
                self.assertEqual(
                    schema_names,
                    {"accounts_name_idx", "accounts_name_guard", "account_names"},
                )
                with self.assertRaises(sqlite3.IntegrityError):
                    restored.execute("UPDATE accounts SET name = '' WHERE id = 1")
            finally:
                restored.close()



    def test_schema_audit_matches_source_after_backup_and_restore(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "disposable.sqlite3"
            backup = Path(directory) / "backup.sqlite3"
            restored = Path(directory) / "isolated-restore.sqlite3"
            self._make_database(source)

            connection = sqlite3.connect(source)
            connection.executescript(
                """
                CREATE INDEX notes_account_idx ON notes(account_id);
                CREATE VIEW note_accounts AS
                    SELECT notes.id, accounts.label
                    FROM notes JOIN accounts ON notes.account_id = accounts.id;
                CREATE TRIGGER notes_content_guard
                BEFORE UPDATE OF encrypted_content ON notes
                WHEN length(NEW.encrypted_content) = 0
                BEGIN
                    SELECT RAISE(ABORT, 'empty encrypted content');
                END;
                PRAGMA user_version = 4;
                PRAGMA application_id = 1313167180;
                """
            )
            connection.commit()
            connection.close()

            create_backup(source, backup)
            create_backup(backup, restored)

            source_report = inspect_database(source)
            backup_report = inspect_database(backup)
            restored_report = inspect_database(restored)

            # The report's filename is expected to differ; all schema and
            # database metadata fields should otherwise remain identical.
            for report in (source_report, backup_report, restored_report):
                report.pop("database")
            self.assertEqual(backup_report, source_report)
            self.assertEqual(restored_report, source_report)
            self.assertEqual(source_report["integrity_check"], "ok")
            self.assertEqual(source_report["database_metadata"]["user_version"], 4)



    def test_schema_audit_detects_index_drift_in_isolated_restore(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "disposable.sqlite3"
            backup = Path(directory) / "backup.sqlite3"
            restored = Path(directory) / "isolated-restore.sqlite3"
            self._make_database(source)

            connection = sqlite3.connect(source)
            connection.execute(
                "CREATE INDEX notes_account_idx ON notes(account_id)"
            )
            connection.commit()
            connection.close()

            create_backup(source, backup)
            create_backup(backup, restored)
            source_report = inspect_database(source)
            restored_before = inspect_database(restored)
            self.assertEqual(source_report, {
                **restored_before,
                "database": source.name,
            })

            # Simulate an unintended schema change in the isolated target.
            connection = sqlite3.connect(restored)
            connection.execute("DROP INDEX notes_account_idx")
            connection.commit()
            connection.close()

            restored_after = inspect_database(restored)
            self.assertNotEqual(source_report["tables"], restored_after["tables"])
            self.assertIn(
                "notes_account_idx",
                [
                    index["name"]
                    for table in source_report["tables"]
                    for index in table["indexes"]
                ],
            )
            self.assertNotIn(
                "notes_account_idx",
                [
                    index["name"]
                    for table in restored_after["tables"]
                    for index in table["indexes"]
                ],
            )


    def test_refuses_to_overwrite_existing_destination(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "source.sqlite3"
            destination = Path(directory) / "existing.sqlite3"
            self._make_database(source)
            destination.write_bytes(b"keep-existing")

            with self.assertRaises(FileExistsError):
                create_backup(source, destination)

            self.assertEqual(destination.read_bytes(), b"keep-existing")

    def test_refuses_same_source_and_destination(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "source.sqlite3"
            self._make_database(source)
            before = source.read_bytes()

            with self.assertRaises(ValueError):
                create_backup(source, source)

            self.assertEqual(source.read_bytes(), before)

    def test_missing_source_fails_without_creating_destination(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "missing.sqlite3"
            destination = Path(directory) / "backup.sqlite3"

            with self.assertRaises(FileNotFoundError):
                create_backup(source, destination)

            self.assertFalse(destination.exists())


    def test_missing_destination_directory_fails_without_changing_source(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "source.sqlite3"
            destination = Path(directory) / "missing" / "backup.sqlite3"
            self._make_database(source)
            before = source.read_bytes()

            with self.assertRaises(FileNotFoundError):
                create_backup(source, destination)

            self.assertFalse(destination.parent.exists())
            self.assertEqual(source.read_bytes(), before)

    def test_racing_destination_creation_is_never_overwritten(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "source.sqlite3"
            destination = Path(directory) / "backup.sqlite3"
            self._make_database(source)

            def create_competing_destination(_source, target):
                Path(target).write_bytes(b"created-by-another-process")
                raise FileExistsError("destination appeared during backup")

            with patch("scripts.backup_sqlite.os.link", side_effect=create_competing_destination):
                with self.assertRaises(FileExistsError):
                    create_backup(source, destination)

            self.assertEqual(destination.read_bytes(), b"created-by-another-process")
            self.assertEqual(list(Path(directory).glob(".backup.sqlite3.*.tmp")), [])

    def test_backup_includes_committed_wal_data(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "wal-source.sqlite3"
            destination = Path(directory) / "wal-backup.sqlite3"
            writer = sqlite3.connect(source)
            try:
                writer.execute("PRAGMA journal_mode=WAL")
                writer.execute("CREATE TABLE events (id INTEGER PRIMARY KEY, value TEXT)")
                writer.commit()
                writer.execute("INSERT INTO events(value) VALUES ('committed-in-wal')")
                writer.commit()

                report = create_backup(source, destination)

                self.assertEqual(report["integrity_check"], "ok")
                backup = sqlite3.connect(destination)
                try:
                    self.assertEqual(
                        backup.execute("SELECT value FROM events").fetchone()[0],
                        "committed-in-wal",
                    )
                finally:
                    backup.close()
            finally:
                writer.close()

    def test_foreign_key_violation_prevents_publishing_backup(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "invalid-source.sqlite3"
            destination = Path(directory) / "invalid-backup.sqlite3"
            connection = sqlite3.connect(source)
            connection.executescript(
                """
                CREATE TABLE parents (id INTEGER PRIMARY KEY);
                CREATE TABLE children (
                    parent_id INTEGER REFERENCES parents(id)
                );
                INSERT INTO children(parent_id) VALUES (999);
                """
            )
            connection.commit()
            connection.close()

            with self.assertRaises(sqlite3.DatabaseError):
                create_backup(source, destination)

            self.assertFalse(destination.exists())
            self.assertEqual(list(Path(directory).glob(".invalid-backup.sqlite3.*.tmp")), [])


    def test_schema_audit_detects_view_and_trigger_drift_in_isolated_restore(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "disposable.sqlite3"
            backup = Path(directory) / "backup.sqlite3"
            restored = Path(directory) / "isolated-restore.sqlite3"
            self._make_database(source)

            connection = sqlite3.connect(source)
            connection.executescript(
                """
                CREATE VIEW note_accounts AS
                    SELECT notes.id, accounts.label
                    FROM notes JOIN accounts ON notes.account_id = accounts.id;
                CREATE TRIGGER notes_content_guard
                BEFORE UPDATE OF encrypted_content ON notes
                WHEN length(NEW.encrypted_content) = 0
                BEGIN
                    SELECT RAISE(ABORT, 'empty encrypted content');
                END;
                """
            )
            connection.commit()
            connection.close()

            create_backup(source, backup)
            create_backup(backup, restored)
            source_report = inspect_database(source)
            restored_before = inspect_database(restored)
            self.assertEqual(source_report["schema_objects"], restored_before["schema_objects"])

            # Simulate missing programmable schema objects only in the isolated copy.
            connection = sqlite3.connect(restored)
            connection.execute("DROP VIEW note_accounts")
            connection.execute("DROP TRIGGER notes_content_guard")
            connection.commit()
            connection.close()

            restored_after = inspect_database(restored)
            self.assertNotEqual(
                source_report["schema_objects"],
                restored_after["schema_objects"],
            )
            self.assertEqual(
                {item["name"] for item in source_report["schema_objects"]},
                {"note_accounts", "notes_content_guard"},
            )
            self.assertEqual(restored_after["schema_objects"], [])
            self.assertEqual(
                {item["name"] for item in inspect_database(source)["schema_objects"]},
                {"note_accounts", "notes_content_guard"},
            )


    def test_backup_refuses_destination_symlink_alias_to_source(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "source.sqlite3"
            alias = Path(directory) / "source-alias.sqlite3"
            self._make_database(source)
            before = source.read_bytes()

            try:
                alias.symlink_to(source)
            except (NotImplementedError, OSError) as exc:
                self.skipTest(f"Symlinks are unavailable: {exc}")

            with self.assertRaises(ValueError):
                create_backup(source, alias)

            self.assertEqual(source.read_bytes(), before)
            self.assertTrue(alias.is_symlink())


    def test_backup_does_not_replace_destination_symlink_to_existing_file(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "source.sqlite3"
            destination = Path(directory) / "backup.sqlite3"
            target = Path(directory) / "keep.bin"
            self._make_database(source)
            target.write_bytes(b"preserve-target")

            try:
                destination.symlink_to(target)
            except (NotImplementedError, OSError) as exc:
                self.skipTest(f"Symlinks are unavailable: {exc}")

            with self.assertRaises(FileExistsError):
                create_backup(source, destination)

            self.assertTrue(destination.is_symlink())
            self.assertEqual(destination.readlink(), target)
            self.assertEqual(target.read_bytes(), b"preserve-target")
            self.assertEqual(list(Path(directory).glob(".backup.sqlite3.*.tmp")), [])


    def test_backup_does_not_replace_dangling_destination_symlink(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "source.sqlite3"
            destination = Path(directory) / "backup.sqlite3"
            missing_target = Path(directory) / "not-created.sqlite3"
            self._make_database(source)

            try:
                destination.symlink_to(missing_target)
            except (NotImplementedError, OSError) as exc:
                self.skipTest(f"Symlinks are unavailable: {exc}")

            with self.assertRaises(FileExistsError):
                create_backup(source, destination)

            self.assertTrue(destination.is_symlink())
            self.assertEqual(destination.readlink(), missing_target)
            self.assertFalse(missing_target.exists())
            self.assertEqual(list(Path(directory).glob(".backup.sqlite3.*.tmp")), [])


if __name__ == "__main__":
    unittest.main()

