"""Tests for the read-only SQLite schema audit utility."""
import os
import sqlite3
import stat
import tempfile
import unittest
from pathlib import Path

from scripts.audit_sqlite_schema import inspect_database


class SQLiteSchemaAuditTests(unittest.TestCase):
    def test_reports_schema_and_foreign_keys_without_exposing_rows(self):
        with tempfile.TemporaryDirectory() as directory:
            database = Path(directory) / "fixture.sqlite3"
            connection = sqlite3.connect(database)
            connection.executescript(
                '''
                PRAGMA foreign_keys = ON;
                PRAGMA user_version = 7;
                PRAGMA application_id = 1313167180;
                CREATE TABLE "account records" (
                    id TEXT PRIMARY KEY,
                    secret TEXT NOT NULL,
                    secret_length INTEGER GENERATED ALWAYS AS (length(secret)) STORED
                );
                CREATE TABLE child (
                    id INTEGER PRIMARY KEY,
                    account_id TEXT REFERENCES "account records"(id)
                );
                CREATE INDEX child_account_idx ON child(account_id);
                CREATE INDEX child_expr_idx
                    ON child(lower(account_id) COLLATE NOCASE DESC)
                    WHERE account_id IS NOT NULL;
                CREATE VIEW child_view AS SELECT id, account_id FROM child;
                CREATE TRIGGER child_insert_guard
                BEFORE INSERT ON child
                BEGIN
                    SELECT CASE WHEN NEW.account_id IS NULL
                    THEN RAISE(ABORT, 'account required') END;
                END;
                INSERT INTO "account records" VALUES ('legacy-001', 'DO_NOT_EXPORT');
                INSERT INTO child VALUES (1, 'legacy-001');
                '''
            )
            connection.commit()
            connection.close()

            before = database.read_bytes()
            report = inspect_database(database)
            after = database.read_bytes()

            self.assertEqual(before, after)
            self.assertEqual(report["mode"], "read_only_schema_metadata")
            self.assertEqual(report["integrity_check"], "ok")
            self.assertEqual(
                report["database_metadata"],
                {
                    "user_version": 7,
                    "application_id": 1313167180,
                    "encoding": "UTF-8",
                },
            )
            self.assertEqual(report["foreign_key_violations"], [])
            self.assertEqual(
                [table["name"] for table in report["tables"]],
                ["account records", "child"],
            )
            account_columns = {
                column["name"]: column
                for column in report["tables"][0]["columns"]
            }
            self.assertEqual(account_columns["secret_length"]["hidden"], 3)
            child = report["tables"][1]
            self.assertEqual(child["foreign_keys"][0]["referenced_table"], "account records")
            self.assertIn("child_account_idx", [index["name"] for index in child["indexes"]])
            expression_index = next(
                index for index in child["indexes"] if index["name"] == "child_expr_idx"
            )
            self.assertTrue(expression_index["partial"])
            self.assertIn("lower(account_id)", expression_index["create_sql"])
            self.assertIn("WHERE account_id IS NOT NULL", expression_index["create_sql"])
            expression_term = next(
                item for item in expression_index["key_columns"] if item["is_key"]
            )
            self.assertEqual(expression_term["column_id"], -2)
            self.assertIsNone(expression_term["name"])
            self.assertTrue(expression_term["descending"])
            self.assertEqual(expression_term["collation"], "NOCASE")
            objects = {(item["type"], item["name"]) for item in report["schema_objects"]}
            self.assertIn(("view", "child_view"), objects)
            self.assertIn(("trigger", "child_insert_guard"), objects)
            self.assertNotIn("DO_NOT_EXPORT", repr(report))
            self.assertNotIn("legacy-001", repr(report))

    def test_reports_hidden_columns_for_virtual_tables_when_fts5_is_available(self):
        with tempfile.TemporaryDirectory() as directory:
            database = Path(directory) / "virtual.sqlite3"
            connection = sqlite3.connect(database)
            try:
                connection.execute("CREATE VIRTUAL TABLE search USING fts5(body)")
            except sqlite3.OperationalError as exc:
                connection.close()
                self.skipTest(f"SQLite FTS5 is unavailable: {exc}")
            connection.close()

            report = inspect_database(database)
            search_table = next(
                table for table in report["tables"] if table["name"] == "search"
            )
            hidden_columns = [
                column for column in search_table["columns"] if column["hidden"]
            ]
            self.assertTrue(hidden_columns)
            self.assertTrue(
                any(column["name"] == "rank" for column in hidden_columns)
            )


    def test_report_output_writes_valid_json_without_changing_source(self):
        import json
        from scripts.audit_sqlite_schema import write_report

        with tempfile.TemporaryDirectory() as directory:
            database = Path(directory) / "source.sqlite3"
            output = Path(directory) / "schema.json"
            connection = sqlite3.connect(database)
            connection.executescript(
                """
                CREATE TABLE accounts (id INTEGER PRIMARY KEY, label TEXT NOT NULL);
                INSERT INTO accounts(label) VALUES ('PRIVATE_ROW_VALUE');
                """
            )
            connection.commit()
            connection.close()

            source_before = database.read_bytes()
            report = inspect_database(database)
            written_path = write_report(report, output, database)

            self.assertEqual(written_path, output.resolve())
            self.assertTrue(output.read_bytes().endswith(b"\n"))
            self.assertEqual(json.loads(output.read_text(encoding="utf-8")), report)
            self.assertNotIn("PRIVATE_ROW_VALUE", output.read_text(encoding="utf-8"))
            self.assertEqual(database.read_bytes(), source_before)



    def test_report_output_does_not_create_missing_parent_directory(self):
        from scripts.audit_sqlite_schema import write_report

        with tempfile.TemporaryDirectory() as directory:
            database = Path(directory) / "source.sqlite3"
            missing_parent = Path(directory) / "not-created"
            output = missing_parent / "schema.json"
            connection = sqlite3.connect(database)
            connection.execute("CREATE TABLE safe_table (id INTEGER)")
            connection.commit()
            connection.close()
            source_before = database.read_bytes()

            with self.assertRaises(FileNotFoundError):
                write_report({"safe": True}, output, database)

            self.assertFalse(missing_parent.exists())
            self.assertEqual(database.read_bytes(), source_before)


    def test_report_output_is_private_to_current_user(self):
        from scripts.audit_sqlite_schema import write_report

        with tempfile.TemporaryDirectory() as directory:
            database = Path(directory) / "source.sqlite3"
            output = Path(directory) / "private-schema.json"
            connection = sqlite3.connect(database)
            connection.execute("CREATE TABLE private_table (id INTEGER)")
            connection.commit()
            connection.close()

            write_report({"schema": "private"}, output, database)

            if os.name == "nt":
                self.skipTest("POSIX file permission bits are not enforced on Windows")
            permissions = stat.S_IMODE(output.stat().st_mode)
            self.assertEqual(permissions & 0o077, 0)
            self.assertEqual(permissions & 0o600, 0o600)


    def test_report_output_refuses_to_overwrite_source_database(self):
        from scripts.audit_sqlite_schema import write_report

        with tempfile.TemporaryDirectory() as directory:
            database = Path(directory) / "source.sqlite3"
            connection = sqlite3.connect(database)
            connection.execute("CREATE TABLE safe_table (id INTEGER)")
            connection.commit()
            connection.close()
            before = database.read_bytes()

            with self.assertRaises(ValueError):
                write_report({"safe": True}, database, database)

            self.assertEqual(database.read_bytes(), before)

    def test_report_output_refuses_dangling_and_existing_target_symlinks(self):
        from scripts.audit_sqlite_schema import write_report

        with tempfile.TemporaryDirectory() as directory:
            database = Path(directory) / "source.sqlite3"
            output = Path(directory) / "schema.json"
            existing_target = Path(directory) / "keep.json"
            dangling_target = Path(directory) / "not-created.json"
            connection = sqlite3.connect(database)
            connection.execute("CREATE TABLE safe_table (id INTEGER)")
            connection.commit()
            connection.close()
            existing_target.write_text("keep-existing", encoding="utf-8")

            try:
                output.symlink_to(existing_target)
            except (NotImplementedError, OSError) as exc:
                self.skipTest(f"Symlinks are unavailable: {exc}")

            with self.assertRaises(FileExistsError):
                write_report({"safe": True}, output, database)
            self.assertTrue(output.is_symlink())
            self.assertEqual(existing_target.read_text(encoding="utf-8"), "keep-existing")

            output.unlink()
            output.symlink_to(dangling_target)
            with self.assertRaises(FileExistsError):
                write_report({"safe": True}, output, database)

            self.assertTrue(output.is_symlink())
            self.assertEqual(output.readlink(), dangling_target)
            self.assertFalse(dangling_target.exists())


    def test_report_output_refuses_source_symlink_alias(self):
        from scripts.audit_sqlite_schema import write_report

        with tempfile.TemporaryDirectory() as directory:
            database = Path(directory) / "source.sqlite3"
            alias = Path(directory) / "source-alias.sqlite3"
            connection = sqlite3.connect(database)
            connection.execute("CREATE TABLE safe_table (id INTEGER)")
            connection.commit()
            connection.close()
            before = database.read_bytes()

            try:
                alias.symlink_to(database)
            except (NotImplementedError, OSError) as exc:
                self.skipTest(f"Symlinks are unavailable: {exc}")

            with self.assertRaises(ValueError):
                write_report({"safe": True}, alias, database)

            self.assertEqual(database.read_bytes(), before)
            self.assertTrue(alias.is_symlink())


    def test_report_output_refuses_to_replace_existing_file(self):
        from scripts.audit_sqlite_schema import write_report

        with tempfile.TemporaryDirectory() as directory:
            database = Path(directory) / "source.sqlite3"
            output = Path(directory) / "schema.json"
            connection = sqlite3.connect(database)
            connection.execute("CREATE TABLE safe_table (id INTEGER)")
            connection.commit()
            connection.close()
            output.write_text("keep-existing", encoding="utf-8")

            with self.assertRaises(FileExistsError):
                write_report({"safe": True}, output, database)

            self.assertEqual(output.read_text(encoding="utf-8"), "keep-existing")


    def test_cli_supports_stdout_and_exclusive_json_output(self):
        import io
        import json
        from contextlib import redirect_stdout
        from unittest.mock import patch
        from scripts.audit_sqlite_schema import main

        with tempfile.TemporaryDirectory() as directory:
            database = Path(directory) / "source.sqlite3"
            output = Path(directory) / "report.json"
            connection = sqlite3.connect(database)
            connection.executescript(
                """
                CREATE TABLE accounts (id INTEGER PRIMARY KEY, display_name TEXT);
                INSERT INTO accounts(display_name) VALUES ('PRIVATE_CLI_ROW');
                """
            )
            connection.commit()
            connection.close()

            stdout = io.StringIO()
            with patch("sys.argv", ["audit_sqlite_schema.py", str(database)]):
                with redirect_stdout(stdout):
                    self.assertEqual(main(), 0)
            stdout_report = json.loads(stdout.getvalue())
            self.assertEqual(stdout_report["mode"], "read_only_schema_metadata")
            self.assertNotIn("PRIVATE_CLI_ROW", stdout.getvalue())
            self.assertFalse(output.exists())

            with patch(
                "sys.argv",
                ["audit_sqlite_schema.py", str(database), "--output", str(output)],
            ):
                self.assertEqual(main(), 0)
            file_report = json.loads(output.read_text(encoding="utf-8"))
            self.assertEqual(file_report, stdout_report)
            self.assertNotIn("PRIVATE_CLI_ROW", output.read_text(encoding="utf-8"))


    def test_missing_database_fails_without_creating_it(self):
        with tempfile.TemporaryDirectory() as directory:
            missing = Path(directory) / "missing.sqlite3"
            with self.assertRaises(FileNotFoundError):
                inspect_database(missing)
            self.assertFalse(missing.exists())


    def test_schema_audit_runs_on_validated_disposable_backup(self):
        from scripts.backup_sqlite import create_backup

        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "source.sqlite3"
            disposable = Path(directory) / "disposable-copy.sqlite3"
            connection = sqlite3.connect(source)
            connection.executescript(
                """
                CREATE TABLE accounts (
                    id TEXT PRIMARY KEY,
                    email TEXT NOT NULL
                );
                CREATE TABLE journal_entries (
                    id INTEGER PRIMARY KEY,
                    user_id TEXT NOT NULL REFERENCES accounts(id),
                    encrypted_content BLOB NOT NULL
                );
                CREATE INDEX journal_user_idx ON journal_entries(user_id);
                INSERT INTO accounts VALUES ('synthetic-account', 'synthetic@example.invalid');
                INSERT INTO journal_entries VALUES (
                    1, 'synthetic-account', X'01020304'
                );
                """
            )
            connection.commit()
            connection.close()

            backup_result = create_backup(source, disposable)
            report = inspect_database(disposable)

            self.assertEqual(backup_result["status"], "validated")
            self.assertEqual(backup_result["integrity_check"], "ok")
            self.assertEqual(report["integrity_check"], "ok")
            self.assertEqual(report["foreign_key_violations"], [])
            self.assertEqual(
                [table["name"] for table in report["tables"]],
                ["accounts", "journal_entries"],
            )
            journal = next(
                table for table in report["tables"]
                if table["name"] == "journal_entries"
            )
            self.assertEqual(
                journal["foreign_keys"][0]["referenced_table"],
                "accounts",
            )
            self.assertNotIn("synthetic@example.invalid", repr(report))
            self.assertNotIn("01020304", repr(report))
            self.assertTrue(source.exists())
            self.assertTrue(disposable.exists())


    def test_quotes_unusual_table_and_index_identifiers_safely(self):
        with tempfile.TemporaryDirectory() as directory:
            database = Path(directory) / "quoted-identifiers.sqlite3"
            connection = sqlite3.connect(database)
            connection.execute(
                'CREATE TABLE "odd "" table" (id INTEGER PRIMARY KEY, value TEXT)'
            )
            connection.execute(
                'CREATE INDEX "idx "" odd" ON "odd "" table"(value)'
            )
            connection.commit()
            connection.close()

            report = inspect_database(database)

            table = next(
                item for item in report["tables"]
                if item["name"] == 'odd " table'
            )
            self.assertIn(
                'idx " odd',
                [index["name"] for index in table["indexes"]],
            )


if __name__ == "__main__":
    unittest.main()
