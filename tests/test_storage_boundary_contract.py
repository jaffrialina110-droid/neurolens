"""Guard the boundary between legacy accounts and the separate Phase 1 store."""

import ast
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class StorageBoundaryContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app_source = (ROOT / "app.py").read_text(encoding="utf-8")
        cls.app_tree = ast.parse(cls.app_source)
        cls.storage_source = (ROOT / "modules/storage.py").read_text(encoding="utf-8")
        cls.adapter_source = (ROOT / "modules/account_adapter.py").read_text(encoding="utf-8")

    def test_active_app_does_not_import_separate_phase_one_auth_or_storage(self):
        imported = set()
        for node in ast.walk(self.app_tree):
            if isinstance(node, ast.Import):
                imported.update(alias.name for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.module:
                imported.add(node.module)
        forbidden = {
            "modules.auth",
            "modules.storage",
            "modules.account_adapter",
            "modules.authenticated_context",
            "modules.identity_mapping",
            "modules.identity_mapping_validation",
        }
        self.assertTrue(forbidden.isdisjoint(imported))
        self.assertNotIn("render_auth(", self.app_source)

    def test_private_healing_uses_its_encrypted_legacy_store_not_phase_one_plaintext_journal(self):
        tree = self.app_tree
        functions = {
            node.name: node
            for node in tree.body
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
        }
        save = ast.get_source_segment(self.app_source, functions["save_private_healing_record"])
        load = ast.get_source_segment(self.app_source, functions["get_private_healing_records"])
        self.assertIn("encrypt_private_data(payload, master_key)", save)
        self.assertIn("INSERT INTO personal_healing_entries", save)
        self.assertIn("decrypt_private_data(", load)
        self.assertIn("WHERE user_id = ?", load)
        self.assertNotIn("modules.storage", save + load)
        self.assertNotIn("INSERT INTO journal_entries", save)

    def test_active_legacy_database_has_its_own_path_setting(self):
        self.assertIn('os.environ.get("NEUROLENS_DB_PATH", "")', self.app_source)
        self.assertIn('DB_PATH = APP_DIR / "neurolens_data.db"', self.app_source)
        self.assertIn("def get_local_db(", self.app_source)

    def test_phase_one_store_uses_a_distinct_database_path_and_integer_identity(self):
        self.assertIn('os.environ.get("NEUROLENS_DB", "neurolens.sqlite3")', self.storage_source)
        self.assertIn("id INTEGER PRIMARY KEY AUTOINCREMENT", self.storage_source)
        self.assertIn("def _require_user_id(user_id):", self.storage_source)

    def test_account_adapter_preserves_legacy_text_identity_without_coercion(self):
        self.assertIn('type(user_id) is not str', self.adapter_source)
        self.assertIn('"legacy_user_id": user_id', self.adapter_source)
        self.assertNotIn("int(user_id)", self.adapter_source)
        self.assertIn('"identity_source": "legacy_app"', self.adapter_source)

    def test_staging_docs_keep_legacy_and_phase_one_db_settings_separate(self):
        docs = (ROOT / "docs/STAGING_PREVIEW_SETUP.md").read_text(encoding="utf-8")
        normalized_docs = " ".join(docs.split())
        self.assertIn("`NEUROLENS_DB_PATH`", docs)
        self.assertIn("`NEUROLENS_DB`", docs)
        self.assertIn("not interchangeable", docs)
        self.assertIn("different schemas", docs)
        self.assertIn(
            "Do not copy legacy Supabase credentials into staging.",
            normalized_docs,
        )

    def test_account_adapter_remains_read_only_and_standalone(self):
        for forbidden in ("sqlite3.connect", "INSERT INTO", "UPDATE users", "DELETE FROM"):
            self.assertNotIn(forbidden, self.adapter_source)
        self.assertNotIn("from_legacy_session_user", self.app_source)


if __name__ == "__main__":
    unittest.main()
