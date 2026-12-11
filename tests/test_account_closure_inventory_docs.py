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


if __name__ == "__main__":
    unittest.main()
