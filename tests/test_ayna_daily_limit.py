"""Behavioral tests for account-scoped, uniquely identified Ayna reservations."""

import ast
import datetime
import secrets
import sqlite3
import tempfile
import threading
import unittest
from pathlib import Path


class AynaDailyLimitTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        app_path = Path(__file__).resolve().parents[1] / "app.py"
        tree = ast.parse(app_path.read_text(encoding="utf-8"))
        wanted = {
            "ayna_reserve_daily_request",
            "ayna_release_daily_request",
            "ayna_finalize_daily_request",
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
            conn.execute(
                """
                CREATE TABLE ai_usage_reservations (
                    id TEXT PRIMARY KEY,
                    user_id TEXT NOT NULL,
                    usage_date TEXT NOT NULL,
                    status TEXT NOT NULL CHECK(status IN ('active', 'released', 'consumed')),
                    created_at TEXT NOT NULL,
                    FOREIGN KEY(user_id) REFERENCES users(id)
                )
                """
            )

        def get_connection():
            conn = sqlite3.connect(self.db_path, timeout=10)
            conn.execute("PRAGMA foreign_keys = ON")
            conn.row_factory = sqlite3.Row
            return conn

        def db_fetch_one(query, values=()):
            with get_connection() as conn:
                row = conn.execute(query, values).fetchone()
                return dict(row) if row is not None else None

        self.namespace = {
            "get_local_db": get_connection,
            "db_fetch_one": db_fetch_one,
            "date": datetime.date,
            "datetime": datetime.datetime,
            "secrets": secrets,
            "sqlite3": sqlite3,
        }
        exec(self.compiled_helpers, self.namespace)

    def tearDown(self):
        self.tempdir.cleanup()

    def count_for_date(self, user_id, usage_date):
        with sqlite3.connect(self.db_path) as conn:
            row = conn.execute(
                "SELECT request_count FROM ai_usage_daily WHERE user_id = ? AND usage_date = ?",
                (user_id, usage_date),
            ).fetchone()
            return row[0] if row else 0

    def test_limit_is_shared_across_sessions_for_same_account(self):
        reserve = self.namespace["ayna_reserve_daily_request"]
        count = self.namespace["ayna_daily_request_count"]
        self.assertTrue(reserve("user-a", 2))
        self.assertTrue(reserve("user-a", 2))
        self.assertIsNone(reserve("user-a", 2))
        self.assertEqual(count("user-a"), 2)

    def test_usage_isolated_between_accounts(self):
        reserve = self.namespace["ayna_reserve_daily_request"]
        count = self.namespace["ayna_daily_request_count"]
        self.assertTrue(reserve("user-a", 1))
        self.assertTrue(reserve("user-b", 1))
        self.assertEqual(count("user-a"), 1)
        self.assertEqual(count("user-b"), 1)

    def test_release_is_idempotent_and_cannot_release_another_request(self):
        reserve = self.namespace["ayna_reserve_daily_request"]
        release = self.namespace["ayna_release_daily_request"]
        count = self.namespace["ayna_daily_request_count"]
        first = reserve("user-a", 2)
        second = reserve("user-a", 2)
        self.assertTrue(release(first))
        self.assertFalse(release(first))
        self.assertEqual(count("user-a"), 1)
        self.assertTrue(release(second))
        self.assertEqual(count("user-a"), 0)

    def test_release_uses_original_reservation_date_after_midnight(self):
        reserve = self.namespace["ayna_reserve_daily_request"]
        release = self.namespace["ayna_release_daily_request"]
        original_day = datetime.date(2026, 12, 23)
        next_day = datetime.date(2026, 12, 24)

        class FakeDate(datetime.date):
            current = original_day

            @classmethod
            def today(cls):
                return cls.current

        self.namespace["date"] = FakeDate
        reservation_id = reserve("user-a", 1)
        self.assertEqual(self.count_for_date("user-a", original_day.isoformat()), 1)
        FakeDate.current = next_day
        self.assertTrue(release(reservation_id))
        self.assertEqual(self.count_for_date("user-a", original_day.isoformat()), 0)
        self.assertEqual(self.count_for_date("user-a", next_day.isoformat()), 0)

    def test_finalized_reservation_cannot_be_released(self):
        reserve = self.namespace["ayna_reserve_daily_request"]
        finalize = self.namespace["ayna_finalize_daily_request"]
        release = self.namespace["ayna_release_daily_request"]
        reservation_id = reserve("user-a", 1)
        self.assertTrue(finalize(reservation_id))
        self.assertFalse(finalize(reservation_id))
        self.assertFalse(release(reservation_id))
        self.assertEqual(self.namespace["ayna_daily_request_count"]("user-a"), 1)

    def test_invalid_identity_or_limit_fails_closed(self):
        reserve = self.namespace["ayna_reserve_daily_request"]
        self.assertIsNone(reserve(None, 10))
        self.assertIsNone(reserve("", 10))
        self.assertIsNone(reserve("user-a", 0))
        self.assertIsNone(reserve("user-a", True))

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

        self.assertEqual(sum(bool(result) for result in results), limit)
        self.assertEqual(self.namespace["ayna_daily_request_count"]("user-a"), limit)


if __name__ == "__main__":
    unittest.main()
