"""Keep the account-closure inventory aligned with legacy app table definitions."""
import ast
import re
import sqlite3
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
APP_SOURCE = (ROOT / "app.py").read_text(encoding="utf-8")
INVENTORY = (
    ROOT / "docs" / "ACCOUNT_CLOSURE_DATA_INVENTORY.md"
).read_text(encoding="utf-8")


class AccountClosureInventoryTests(unittest.TestCase):
    def test_every_legacy_app_table_definition_is_listed(self):
        source_tables = {
            name.lower()
            for name in re.findall(
                r"CREATE TABLE IF NOT EXISTS\s+([A-Za-z_][A-Za-z0-9_]*)",
                APP_SOURCE,
                flags=re.IGNORECASE,
            )
        }
        documented_tables = {
            name.lower()
            for name in re.findall(r"\| `([A-Za-z_][A-Za-z0-9_]*)` \|", INVENTORY)
        }
        self.assertEqual(len(source_tables), 19)
        self.assertEqual(source_tables - documented_tables, set())

    def test_inventory_is_explicitly_non_destructive_and_not_a_release_approval(self):
        self.assertIn("no account-closure code or schema migration is implemented", INVENTORY)
        self.assertIn("**HOLD", INVENTORY)
        self.assertIn("No production database", INVENTORY)
        self.assertIn("Existing access-revocation controls are not account closure", INVENTORY)
        self.assertIn("no end-user account-close/delete route", INVENTORY)

    def test_runtime_database_planes_are_documented_and_separated(self):
        app = APP_SOURCE
        storage = (ROOT / "modules" / "storage.py").read_text(encoding="utf-8")
        runtime = (ROOT / "modules" / "postgres_neurosocial_runtime.py").read_text(encoding="utf-8")
        postgres = (ROOT / "modules" / "staging_postgres.py").read_text(encoding="utf-8")
        self.assertIn('os.environ.get("NEUROLENS_DB_PATH", "")', app)
        self.assertIn('os.environ.get("NEUROLENS_DB", "neurolens.sqlite3")', storage)
        self.assertNotIn("modules.storage", app)
        self.assertIn("SqlitePrivateAskAynaStore", app)
        self.assertIn("connection_factory=get_local_db", app)
        self.assertIn('NEUROLENS_ENABLE_POSTGRES_NEUROSOCIAL', runtime)
        self.assertIn("staging_database_connection", runtime)
        self.assertIn("not the primary account database", postgres)
        self.assertIn("## 2026-12-14 runtime wiring verification", INVENTORY)
        self.assertIn("disabled by default", INVENTORY)

    def test_sensitive_and_attribution_tables_are_included(self):
        for table in (
            "personal_healing_entries",
            "journal_entries",
            "journal_vault",
            "private_vault_lockouts",
            "audit_logs",
            "staff_tasks",
            "research_projects",
        ):
            with self.subTest(table=table):
                self.assertRegex(INVENTORY, rf"\| `{table}` \|")



    def test_all_legacy_runtime_initializers_create_schema_in_disposable_sqlite_database(self):
        tree = ast.parse(APP_SOURCE)
        initializer_names = (
            "initialize_database",
            "initialize_private_journal",
            "initialize_appointment_table",
            "initialize_staff_tables",
            "initialize_extension_registry",
        )
        functions = {
            node.name: node for node in tree.body
            if isinstance(node, ast.FunctionDef)
            and node.name in initializer_names
        }
        self.assertEqual(set(functions), set(initializer_names))

        with tempfile.TemporaryDirectory() as directory:
            database_path = Path(directory) / "account-closure-fixture.sqlite3"

            def disposable_connection():
                connection = sqlite3.connect(str(database_path))
                connection.execute("PRAGMA foreign_keys = ON")
                connection.row_factory = sqlite3.Row
                return connection

            def disposable_execute(query, values=()):
                connection = disposable_connection()
                try:
                    connection.execute(query, values)
                    connection.commit()
                    return True
                except sqlite3.Error:
                    connection.rollback()
                    return False
                finally:
                    connection.close()

            def disposable_fetch_all(query, values=()):
                connection = disposable_connection()
                try:
                    return connection.execute(query, values).fetchall()
                finally:
                    connection.close()

            isolated_module = ast.Module(
                body=[functions[name] for name in initializer_names],
                type_ignores=[],
            )
            namespace = {
                "get_local_db": disposable_connection,
                "db_execute": disposable_execute,
                "db_fetch_all": disposable_fetch_all,
                "ADVANCED_STAGE_MODULES": {},
            }
            exec(
                compile(ast.fix_missing_locations(isolated_module), "<isolated-app-initializers>", "exec"),
                namespace,
            )
            for name in initializer_names:
                result = namespace[name]()
                if name == "initialize_appointment_table":
                    self.assertTrue(result)

            connection = sqlite3.connect(str(database_path))
            try:
                actual_tables = {
                    row[0] for row in connection.execute(
                        "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
                    )
                }
                expected_tables = {
                    "users", "user_settings", "ai_conversations", "ai_messages",
                    "challenge_results", "journal_entries", "personal_healing_entries",
                    "research_bookmarks", "appointment_requests", "audit_logs",
                    "login_rate_limits", "journal_vault", "private_vault_lockouts",
                    "staff_members", "staff_tasks", "staff_role_audit_events",
                    "research_projects", "extension_registry", "schema_migrations",
                }
                self.assertEqual(actual_tables, expected_tables)

                foreign_keys = {
                    table: connection.execute(
                        f"PRAGMA foreign_key_list({table})"
                    ).fetchall()
                    for table in sorted(actual_tables)
                }
                self.assertEqual(len(foreign_keys["user_settings"]), 1)
                self.assertEqual(len(foreign_keys["ai_messages"]), 2)
                for table in (
                    "challenge_results", "journal_entries",
                    "personal_healing_entries", "research_bookmarks",
                    "journal_vault", "private_vault_lockouts",
                ):
                    self.assertEqual(len(foreign_keys[table]), 1, table)
                for table, constraints in foreign_keys.items():
                    for constraint in constraints:
                        self.assertEqual(constraint[6].upper(), "NO ACTION", table)

                appointment_columns = {
                    row[1] for row in connection.execute(
                        "PRAGMA table_info(appointment_requests)"
                    )
                }
                self.assertTrue({
                    "message", "fee", "payment_status", "appointment_status"
                }.issubset(appointment_columns))
            finally:
                connection.close()

    def test_private_ask_ayna_tables_are_in_closure_inventory(self):
        source = (
            ROOT / "modules" / "private_ask_ayna_store.py"
        ).read_text(encoding="utf-8")
        table_definitions = re.findall(
            r"CREATE TABLE IF NOT EXISTS\s+([A-Za-z_][A-Za-z0-9_]*)\s*\((.*?)\n\s*\)",
            source,
            flags=re.IGNORECASE | re.DOTALL,
        )
        table_names = {name.lower() for name, _body in table_definitions}
        self.assertEqual(
            table_names,
            {"private_ask_ayna_conversations", "private_ask_ayna_messages"},
        )
        for name, body in table_definitions:
            with self.subTest(table=name):
                self.assertIn(f"`{name}`", INVENTORY)
                self.assertRegex(body, r"FOREIGN KEY\s*\(user_id\)\s*REFERENCES\s+users\(id\)")
                self.assertNotRegex(body, r"ON DELETE\s+CASCADE")
        message_body = next(
            body for name, body in table_definitions
            if name.lower() == "private_ask_ayna_messages"
        )
        self.assertIn("conversation_id TEXT NOT NULL", message_body)
        self.assertNotRegex(
            message_body,
            r"FOREIGN KEY\s*\(conversation_id\)",
        )


    def test_proposed_retention_matrix_covers_sensitive_and_cross_database_data(self):
        required_sections = (
            "Proposed account-closure retention matrix",
            "`users`, `user_settings`",
            "`journal_entries`, `personal_healing_entries`, `journal_vault`",
            "`private_ask_ayna_conversations`, `private_ask_ayna_messages`",
            "`ai_conversations`, `ai_messages`",
            "`appointment_requests`",
            "`audit_logs`, `login_rate_limits`",
            "`staff_members`, `staff_role_audit_events`",
            "`staff_tasks`, `research_projects`",
            "`friend_reports`",
            "Backups and exports",
        )
        for section in required_sections:
            with self.subTest(section=section):
                self.assertIn(section, INVENTORY)

    def test_closure_state_machine_and_failure_guards_are_documented(self):
        for state in (
            "**Requested:**",
            "**Restricted:**",
            "**Review hold:**",
            "**Processing:**",
            "**Verified:**",
            "**Backup expiry:**",
        ):
            with self.subTest(state=state):
                self.assertIn(state, INVENTORY)
        for guard in (
            "If session revocation fails, stop before destructive work.",
            "roll it back and leave the account restricted",
            "durable pending state",
            "idempotent",
            "Never log journal text",
            "closure tombstone/denylist",
        ):
            with self.subTest(guard=guard):
                self.assertIn(guard, INVENTORY)

    def test_retention_matrix_is_unapproved_and_does_not_authorize_deletion(self):
        self.assertIn("NOT YET APPROVED", INVENTORY)
        self.assertIn("draft only", INVENTORY)
        self.assertIn("Do not implement destructive behavior from this draft alone.", INVENTORY)
        self.assertIn("no account-closure code or schema migration is implemented", INVENTORY)
        self.assertIn("**HOLD", INVENTORY)

    def test_neurosocial_report_retention_risk_is_explicit(self):
        self.assertIn("friend_reports", INVENTORY)
        self.assertIn("either the reporter or reported account", INVENTORY)
        self.assertIn("safety/moderation history", INVENTORY)
        self.assertIn("pseudonymized", INVENTORY)


if __name__ == "__main__":
    unittest.main()
