"""Behavioral tests for account-scoped daily Ayna request reservations."""

import ast
import sqlite3
import tempfile
import threading
import unittest
from datetime import date
from pathlib import Path


class AynaDailyLimitTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        app_path = Path(__file__).resolve().parents[1] / "app.py"
        tree = ast.parse(app_path.read_text(encoding="utf-8"))
        wanted = {
            "ayna_reserve_daily_request",
            "ayna_release_daily_request",
            "ayna_daily_request_count",
        }
        nodes = [
            node for node in tree.body
            if isinstance(node, ast.FunctionDef) and node.name in wanted
        ]
        if {node.name for node in nodes} != wanted:
            raise AssertionError("Ayna daily usage helper definitions are missing")
        cls.compiled_helpers = compile(
            ast.Module(body=nodes, type_ignores=[]), str(app_path), "exec"
        )

    def setUp(self):
        self.tempdir = tempfile.TemporaryDirectory()
        self.db_path = str(Path(self.tempdir.name) / "usage.sqlite3")
        with sqlite3.connect(self.db_path) as conn:
            conn.execute("CREATE TABLE users (id TEXT PRIMARY KEY)")
            conn.execute("INSERT INTO users (id) VALUES ('user-a'), ('user-b')")
            conn.execute(
                """
                CREATE TABLE ai_usage_daily (
                    user_id TEXT NOT NULL,
                    usage_date TEXT NOT NULL,
                    request_count INTEGER NOT NULL DEFAULT 0 CHECK(request_count >= 0),
                    PRIMARY KEY (user_id, usage_date),
                    FOREIGN KEY(user_id) REFERENCES users(id)
                )
                """
            )

        def get_connection():
            conn = sqlite3.connect(self.db_path, timeout=10)
            conn.execute("PRAGMA foreign_keys = ON")
            return conn

        def db_fetch_one(query, values=()):
            with get_connection() as conn:
                row = conn.execute(query, values).fetchone()
                if row is None:
                    return None
                return {"request_count": row[0]}

        self.namespace = {
            "get_local_db": get_connection,
            "db_fetch_one": db_fetch_one,
            "date": date,
            "sqlite3": sqlite3,
        }
        exec(self.compiled_helpers, self.namespace)

    def tearDown(self):
        self.tempdir.cleanup()

    def test_limit_is_shared_across_sessions_for_same_account(self):
        reserve = self.namespace["ayna_reserve_daily_request"]
        count = self.namespace["ayna_daily_request_count"]
        self.assertTrue(reserve("user-a", 2))
        self.assertTrue(reserve("user-a", 2))
        self.assertFalse(reserve("user-a", 2))
        self.assertEqual(count("user-a"), 2)

    def test_usage_isolated_between_accounts(self):
        reserve = self.namespace["ayna_reserve_daily_request"]
        count = self.namespace["ayna_daily_request_count"]
        self.assertTrue(reserve("user-a", 1))
        self.assertTrue(reserve("user-b", 1))
        self.assertEqual(count("user-a"), 1)
        self.assertEqual(count("user-b"), 1)

    def test_failed_generation_can_release_reservation(self):
        reserve = self.namespace["ayna_reserve_daily_request"]
        release = self.namespace["ayna_release_daily_request"]
        count = self.namespace["ayna_daily_request_count"]
        self.assertTrue(reserve("user-a", 1))
        self.assertTrue(release("user-a"))
        self.assertEqual(count("user-a"), 0)
        self.assertTrue(reserve("user-a", 1))

    def test_invalid_identity_or_limit_fails_closed(self):
        reserve = self.namespace["ayna_reserve_daily_request"]
        self.assertFalse(reserve(None, 10))
        self.assertFalse(reserve("", 10))
        self.assertFalse(reserve("user-a", 0))
        self.assertFalse(reserve("user-a", True))

    def test_usage_count_reports_unavailable_when_database_fails(self):
        count = self.namespace["ayna_daily_request_count"]
        self.namespace["db_fetch_one"] = lambda *args, **kwargs: (_ for _ in ()).throw(
            sqlite3.OperationalError("database unavailable")
        )
        self.assertIsNone(count("user-a"))
        self.assertIsNone(count(None))

    def test_concurrent_reservations_never_exceed_limit(self):
        reserve = self.namespace["ayna_reserve_daily_request"]
        limit = 5
        barrier = threading.Barrier(12)
        results = []
        result_lock = threading.Lock()

        def worker():
            barrier.wait()
            result = reserve("user-a", limit)
            with result_lock:
                results.append(result)

        threads = [threading.Thread(target=worker) for _ in range(12)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()

        self.assertEqual(sum(results), limit)
        self.assertEqual(self.namespace["ayna_daily_request_count"]("user-a"), limit)


if __name__ == "__main__":
    unittest.main()
