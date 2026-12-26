"""Tests for the read-only account deletion dependency inventory."""
import sqlite3
import unittest

from modules.account_deletion_preflight import audit_account_deletion_dependencies


class AccountDeletionPreflightTests(unittest.TestCase):
    def setUp(self):
        self.connection = sqlite3.connect(":memory:")
        self.connection.executescript("""
            CREATE TABLE users (id TEXT PRIMARY KEY);
            CREATE TABLE secure_appointment_requests (
                request_id TEXT PRIMARY KEY,
                patient_user_id TEXT NOT NULL,
                professional_user_id TEXT NOT NULL
            );
            CREATE TABLE appointment_notifications (
                notification_id TEXT PRIMARY KEY,
                recipient_user_id TEXT NOT NULL,
                message TEXT NOT NULL
            );
            CREATE TABLE audit_events (
                event_id TEXT PRIMARY KEY,
                actor_user_id TEXT NOT NULL
            );
            CREATE TABLE payment_transactions (
                transaction_id TEXT PRIMARY KEY,
                user_id TEXT NOT NULL
            );
            CREATE TABLE payment_ledger_entries (
                entry_id TEXT PRIMARY KEY,
                transaction_id TEXT NOT NULL,
                FOREIGN KEY(transaction_id) REFERENCES payment_transactions(transaction_id)
            );
            CREATE TABLE composite_parent (
                part_a TEXT NOT NULL,
                part_b TEXT NOT NULL,
                user_id TEXT NOT NULL,
                PRIMARY KEY (part_a, part_b)
            );
            CREATE TABLE composite_child (
                child_id TEXT PRIMARY KEY,
                parent_a TEXT NOT NULL,
                parent_b TEXT NOT NULL,
                FOREIGN KEY(parent_a, parent_b)
                    REFERENCES composite_parent(part_a, part_b)
            );
            CREATE TABLE unrelated_rows (
                id TEXT PRIMARY KEY,
                value TEXT NOT NULL
            );
            CREATE TABLE dual_reference_parent (
                id TEXT PRIMARY KEY,
                user_id TEXT NOT NULL,
                owner_user_id TEXT NOT NULL
            );
            CREATE TABLE dual_reference_child (
                id TEXT PRIMARY KEY,
                parent_id TEXT NOT NULL,
                FOREIGN KEY(parent_id) REFERENCES dual_reference_parent(id)
            );
            INSERT INTO users VALUES ('u1'), ('u2');
            INSERT INTO secure_appointment_requests
                VALUES ('a1', 'u1', 'u2'), ('a2', 'u2', 'u1');
            INSERT INTO appointment_notifications
                VALUES ('n1', 'u1', 'private message');
            INSERT INTO audit_events VALUES ('e1', 'u1');
            INSERT INTO payment_transactions VALUES ('p1', 'u1');
            INSERT INTO payment_ledger_entries VALUES ('l1', 'p1');
            INSERT INTO composite_parent VALUES ('a', 'b', 'u1');
            INSERT INTO composite_parent VALUES ('x', 'b', 'u2');
            INSERT INTO composite_child VALUES ('c1', 'a', 'b');
            INSERT INTO composite_child VALUES ('c2', 'x', 'b');
            INSERT INTO unrelated_rows VALUES ('x1', 'not user scoped');
            INSERT INTO dual_reference_parent VALUES ('dp1', 'u1', 'u1');
            INSERT INTO dual_reference_child VALUES ('dc1', 'dp1');
        """)

    def tearDown(self):
        self.connection.close()

    def test_counts_direct_account_references_without_exposing_content(self):
        result = audit_account_deletion_dependencies(self.connection, "u1")
        counts = {
            (item["table"], item["column"]): item["row_count"]
            for item in result["references"]
        }
        self.assertEqual(counts, {
            ("appointment_notifications", "recipient_user_id"): 1,
            ("payment_transactions", "user_id"): 1,
            ("composite_parent", "user_id"): 1,
            ("dual_reference_parent", "user_id"): 1,
            ("dual_reference_parent", "owner_user_id"): 1,
            ("audit_events", "actor_user_id"): 1,
            ("secure_appointment_requests", "patient_user_id"): 1,
            ("secure_appointment_requests", "professional_user_id"): 1,
        })
        self.assertNotIn("private message", repr(result))
        indirect = {
            (item["table"], item["parent_table"]): item["row_count"]
            for item in result["indirect_child_references"]
        }
        self.assertEqual(indirect, {
            ("dual_reference_child", "dual_reference_parent"): 1,
            ("payment_ledger_entries", "payment_transactions"): 1,
        })
        self.assertNotIn(
            ("composite_child", "composite_parent"),
            indirect,
            "Composite foreign keys must not be counted as independent columns.",
        )
        self.assertTrue(result["read_only"])
        self.assertIn({
            "foreign_key_id": 0,
            "sequence": 0,
            "child_table": "payment_ledger_entries",
            "child_column": "transaction_id",
            "parent_table": "payment_transactions",
            "parent_column": "transaction_id",
            "on_delete": "NO ACTION",
        }, result["foreign_key_edges"])
        self.assertFalse(result["complete_erasure_assessment"])
        self.assertTrue(all(
            item["classification"] == "manual_review_required"
            for item in result["references"]
        ))

    def test_one_hop_child_count_deduplicates_parent_matches(self):
        result = audit_account_deletion_dependencies(self.connection, "u1")
        matches = [
            item for item in result["indirect_child_references"]
            if item["table"] == "dual_reference_child"
        ]
        self.assertEqual(len(matches), 1)
        self.assertEqual(matches[0]["row_count"], 1)
        self.assertEqual(matches[0]["relationship_depth"], 1)

    def test_unknown_account_is_rejected(self):
        with self.assertRaises(ValueError):
            audit_account_deletion_dependencies(self.connection, "missing")

    def test_invalid_account_ids_are_rejected(self):
        for value in ("", "   ", "x" * 129, None):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    audit_account_deletion_dependencies(self.connection, value)

    def test_inventory_executes_no_data_mutations(self):
        statements = []
        self.connection.set_trace_callback(statements.append)
        audit_account_deletion_dependencies(self.connection, "u1")
        self.assertFalse(any(
            statement.lstrip().upper().startswith(
                ("INSERT", "UPDATE", "DELETE", "REPLACE", "CREATE", "DROP", "ALTER")
            )
            for statement in statements
        ))


if __name__ == "__main__":
    unittest.main()
