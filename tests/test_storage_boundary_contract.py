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

    def test_active_app_does_not_import_separate_phase_one_storage(self):
        imported = set()
        for node in ast.walk(self.app_tree):
            if isinstance(node, ast.Import):
                imported.update(alias.name for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.module:
                imported.add(node.module)
        self.assertFalse(
            any(name == "modules.storage" or name.startswith("modules.storage.") for name in imported)
        )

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

    def test_account_adapter_remains_read_only_and_standalone(self):
        for forbidden in ("sqlite3.connect", "INSERT INTO", "UPDATE users", "DELETE FROM"):
            self.assertNotIn(forbidden, self.adapter_source)
        self.assertNotIn("from_legacy_session_user", self.app_source)


if __name__ == "__main__":
    unittest.main()
