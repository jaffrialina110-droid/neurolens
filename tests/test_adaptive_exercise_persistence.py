"""Regression tests for account-scoped Adaptive Exercise persistence."""

import ast
import json
import secrets
import unittest
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace


class AdaptiveExercisePersistenceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        source = Path(__file__).resolve().parents[1] / "app.py"
        tree = ast.parse(source.read_text(encoding="utf-8"))
        functions = {
            node.name: node for node in tree.body
            if isinstance(node, ast.FunctionDef)
        }
        module = ast.Module(
            body=[
                functions["save_challenge_result"],
                functions["save_adaptive_exercise_result"],
            ],
            type_ignores=[],
        )
        ast.fix_missing_locations(module)
        cls.code = compile(module, str(source), "exec")

    def setUp(self):
        self.writes = []
        self.authenticated = True
        self.state = SimpleNamespace(user_id="account-A")
        self.namespace = {
            "st": SimpleNamespace(session_state=self.state),
            "require_login": lambda: self.authenticated,
            "db_execute": lambda query, values=(): (
                self.writes.append((query, values)) or True
            ),
            "secrets": secrets,
            "json": json,
            "datetime": datetime,
        }
        # Bind the instance-level authentication switch for each test.
        self.namespace["require_login"] = lambda: self.authenticated
        exec(self.code, self.namespace)

    def test_result_is_saved_with_authenticated_session_owner(self):
        result = {
            "category": "Attention",
            "level": 2,
            "score": 245,
            "correct": 4,
            "total": 5,
            "accuracy": 80,
            "time": 12,
            "timestamp": "untrusted-client-time",
            "user_id": "attacker-account",
        }

        saved = self.namespace["save_adaptive_exercise_result"](result)

        self.assertTrue(saved)
        self.assertEqual(len(self.writes), 1)
        query, values = self.writes[0]
        self.assertIn("INSERT INTO challenge_results", query)
        self.assertEqual(values[1], "account-A")
        self.assertEqual(values[2], "Adaptive Exercise — Attention")
        self.assertEqual(values[3], 245.0)
        details = json.loads(values[4])
        self.assertEqual(details, {
            "level": 2,
            "correct": 4,
            "total": 5,
            "accuracy": 80,
            "elapsed_seconds": 12,
        })
        self.assertNotIn("attacker-account", values)
        self.assertNotIn("untrusted-client-time", values)

    def test_logged_out_user_cannot_persist_exercise_result(self):
        self.authenticated = False
        saved = self.namespace["save_adaptive_exercise_result"]({
            "category": "Memory",
            "score": 100,
        })
        self.assertFalse(saved)
        self.assertEqual(self.writes, [])

    def test_malformed_result_is_rejected_without_database_write(self):
        for result in (None, [], "Attention"):
            with self.subTest(result=result):
                self.assertFalse(
                    self.namespace["save_adaptive_exercise_result"](result)
                )
        self.assertEqual(self.writes, [])

    def test_database_owner_comes_from_session_not_result_payload(self):
        result = {
            "category": "Working Memory",
            "score": 50,
            "user_id": "different-user",
        }
        self.namespace["save_adaptive_exercise_result"](result)
        self.assertEqual(self.writes[0][1][1], "account-A")


if __name__ == "__main__":
    unittest.main()
