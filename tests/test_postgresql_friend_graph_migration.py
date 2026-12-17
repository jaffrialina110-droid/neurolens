"""Contract checks for the guarded PostgreSQL NeuroSocial migration.

These tests inspect the migration source; they do not execute it against a
PostgreSQL server. Hosted migration verification remains a separate gate.
"""

from pathlib import Path
import unittest


MIGRATION = (
    Path(__file__).resolve().parents[1]
    / "migrations"
    / "postgresql"
    / "001_neurosocial_friend_graph.sql"
)


class PostgreSQLFriendGraphMigrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.sql = MIGRATION.read_text(encoding="utf-8").lower()

    def test_migration_checks_parent_users_contract_before_creating_tables(self):
        guard = self.sql.index("do $$")
        first_create = self.sql.index("create table")
        self.assertLess(guard, first_create)
        self.assertIn("active_type <> 'boolean'", self.sql)
        self.assertIn("id_type not in ('text', 'character varying', 'character')", self.sql)
        self.assertIn("username", self.sql)
        self.assertIn("display_name", self.sql)
        self.assertIn("raise exception", self.sql)

    def test_all_friend_graph_tables_reference_existing_users(self):
        for table in (
            "friend_request_preferences",
            "friend_requests",
            "friend_request_events",
            "friend_reports",
            "friendships",
            "friend_blocks",
        ):
            with self.subTest(table=table):
                start = self.sql.index(f"create table if not exists {table}")
                next_create = self.sql.find("create table if not exists", start + 1)
                statement = self.sql[start: next_create if next_create >= 0 else len(self.sql)]
                self.assertIn("references users(id) on delete cascade", statement)

    def test_pending_request_uniqueness_and_status_constraints_are_preserved(self):
        self.assertIn(
            "create unique index if not exists uq_friend_request_pending_direction",
            self.sql,
        )
        self.assertIn("where status = 'pending'", self.sql)
        self.assertIn(
            "check (status in ('pending', 'accepted', 'declined', 'cancelled'))",
            self.sql,
        )

    def test_boolean_preferences_and_pair_invariants_are_database_enforced(self):
        self.assertIn("allow_requests boolean not null default true", self.sql)
        self.assertIn("discoverable boolean not null default false", self.sql)
        self.assertIn("check (user_low_id < user_high_id)", self.sql)
        self.assertIn("check (blocker_id <> blocked_id)", self.sql)
        self.assertIn("check (requester_id <> recipient_id)", self.sql)
        self.assertIn("check (reporter_id <> reported_id)", self.sql)

    def test_migration_does_not_alter_or_copy_existing_user_data(self):
        self.assertNotIn("alter table users", self.sql)
        self.assertNotIn("insert into users", self.sql)
        self.assertNotIn("update users", self.sql)
        self.assertNotIn("delete from users", self.sql)


if __name__ == "__main__":
    unittest.main()
