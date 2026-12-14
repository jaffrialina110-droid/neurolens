"""Keep the account-closure inventory aligned with legacy app table definitions."""
import re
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


    def test_private_ask_ayna_tables_are_in_closure_inventory(self):
        source = (
            ROOT / "modules" / "private_ask_ayna_store.py"
        ).read_text(encoding="utf-8")
        table_definitions = re.findall(
            r"CREATE TABLE IF NOT EXISTS\\s+([A-Za-z_][A-Za-z0-9_]*)\\s*\\((.*?)\\n\\s*\\)",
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
                self.assertRegex(body, r"FOREIGN KEY\\s*\\(user_id\\)\\s*REFERENCES\\s+users\\(id\\)")
                self.assertNotRegex(body, r"ON DELETE\\s+CASCADE")
        message_body = next(
            body for name, body in table_definitions
            if name.lower() == "private_ask_ayna_messages"
        )
        self.assertIn("conversation_id TEXT NOT NULL", message_body)
        self.assertNotRegex(
            message_body,
            r"FOREIGN KEY\\s*\\(conversation_id\\)",
        )


if __name__ == "__main__":
    unittest.main()
