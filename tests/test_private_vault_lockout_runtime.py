"""Runtime SQLite regression tests for persistent private-vault lockout helpers.

The exact helper function ASTs are loaded from app.py and executed against
an isolated temporary SQLite database. This avoids importing the full
Streamlit application while exercising the production helper bodies.
"""

import ast
from concurrent.futures import ThreadPoolExecutor
import sqlite3
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace


class PrivateVaultLockoutRuntimeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        app_path = Path(__file__).resolve().parents[1] / "app.py"
        tree = ast.parse(app_path.read_text(encoding="utf-8"))
        wanted = {
            "private_vault_attempts_blocked",
            "record_private_vault_failure",
            "reset_private_vault_attempts",
        }
        definitions = [
            node for node in tree.body
            if isinstance(node, ast.FunctionDef) and node.name in wanted
        ]
        found = {node.name for node in definitions}
        if found != wanted:
            raise AssertionError(
                f"Missing production lockout helpers: {sorted(wanted - found)}"
            )
        module = ast.Module(body=definitions, type_ignores=[])
        ast.fix_missing_locations(module)
        cls.code = compile(module, str(app_path), "exec")

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db_path = Path(self.temp_dir.name) / "lockout.sqlite3"
        self.user_id = "user-a"

        def connect():
            connection = sqlite3.connect(str(self.db_path), timeout=5)
            connection.row_factory = sqlite3.Row
            connection.execute("PRAGMA foreign_keys = ON")
            return connection

        connection = connect()
        connection.executescript(
            """
            CREATE TABLE users (id TEXT PRIMARY KEY);
            INSERT INTO users (id) VALUES ('user-a'), ('user-b');
            CREATE TABLE journal_vault_attempts (
                user_id TEXT PRIMARY KEY,
                failed_attempts INTEGER NOT NULL DEFAULT 0,
                lock_until REAL,
                FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE
            );
            """
        )
        connection.commit()
        connection.close()

        self.namespace = {
            "sqlite3": sqlite3,
            "time": time,
            "get_local_db": connect,
            "st": SimpleNamespace(
                session_state=SimpleNamespace(user_id=self.user_id)
            ),
            "db_execute": self._db_execute,
        }
        exec(self.code, self.namespace)

    def tearDown(self):
        self.temp_dir.cleanup()

    def _db_execute(self, sql, params=()):
        connection = sqlite3.connect(str(self.db_path), timeout=5)
        try:
            cursor = connection.execute(sql, params)
            connection.commit()
            return cursor.rowcount > 0
        finally:
            connection.close()

    def _set_user(self, user_id):
        self.namespace["st"].session_state.user_id = user_id

    def _row(self, user_id):
        connection = sqlite3.connect(str(self.db_path))
        try:
            return connection.execute(
                "SELECT failed_attempts, lock_until "
                "FROM journal_vault_attempts WHERE user_id = ?",
                (user_id,),
            ).fetchone()
        finally:
            connection.close()

    def test_five_failures_lock_user_and_four_do_not(self):
        record = self.namespace["record_private_vault_failure"]
        blocked = self.namespace["private_vault_attempts_blocked"]

        for _ in range(4):
            self.assertFalse(record())
            self.assertFalse(blocked())

        self.assertTrue(record())
        self.assertTrue(blocked())
        self.assertEqual(self._row("user-a")[0], 5)

    def test_lockout_is_isolated_per_user(self):
        record = self.namespace["record_private_vault_failure"]
        blocked = self.namespace["private_vault_attempts_blocked"]

        for _ in range(5):
            record()

        self.assertTrue(blocked())
        self._set_user("user-b")
        self.assertFalse(blocked())
        self.assertFalse(record())
        self.assertEqual(self._row("user-b")[0], 1)
        self.assertEqual(self._row("user-a")[0], 5)

    def test_expired_lockout_resets_attempt_count(self):
        record = self.namespace["record_private_vault_failure"]
        blocked = self.namespace["private_vault_attempts_blocked"]

        for _ in range(5):
            record()
        self.assertTrue(blocked())

        connection = sqlite3.connect(str(self.db_path))
        connection.execute(
            "UPDATE journal_vault_attempts SET lock_until = ? "
            "WHERE user_id = ?",
            (time.time() - 1, "user-a"),
        )
        connection.commit()
        connection.close()

        self.assertFalse(blocked())
        self.assertEqual(self._row("user-a"), (0, None))
        self.assertFalse(record())
        self.assertEqual(self._row("user-a")[0], 1)

    def test_success_reset_clears_failures_and_lock(self):
        record = self.namespace["record_private_vault_failure"]
        reset = self.namespace["reset_private_vault_attempts"]
        blocked = self.namespace["private_vault_attempts_blocked"]

        for _ in range(5):
            record()
        self.assertTrue(blocked())

        self.assertTrue(reset())
        self.assertFalse(blocked())
        self.assertEqual(self._row("user-a"), (0, None))

    def test_connection_open_failure_fails_closed(self):
        def unavailable_database():
            raise sqlite3.OperationalError("database unavailable")

        self.namespace["get_local_db"] = unavailable_database
        self.assertTrue(self.namespace["private_vault_attempts_blocked"]())
        self.assertTrue(self.namespace["record_private_vault_failure"]())


    def test_concurrent_failures_are_not_lost(self):
        record = self.namespace["record_private_vault_failure"]
        worker_count = 10

        # Each worker opens its own SQLite connection through the production
        # helper. BEGIN IMMEDIATE must serialize the increments safely.
        with ThreadPoolExecutor(max_workers=worker_count) as executor:
            results = list(executor.map(lambda _: record(), range(worker_count)))

        self.assertEqual(self._row("user-a")[0], worker_count)
        self.assertTrue(self.namespace["private_vault_attempts_blocked"]())
        self.assertTrue(any(results))


    def test_reset_connection_failure_returns_false_without_raising(self):
        def unavailable_database():
            raise sqlite3.OperationalError("database unavailable")

        self.namespace["get_local_db"] = unavailable_database
        self.assertFalse(self.namespace["reset_private_vault_attempts"]())


if __name__ == "__main__":
    unittest.main()
