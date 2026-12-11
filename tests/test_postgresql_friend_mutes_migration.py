"""Contract tests for the isolated PostgreSQL NeuroSocial mute migration."""

from pathlib import Path
import unittest


MIGRATION = (
    Path(__file__).resolve().parents[1]
    / "migrations"
    / "postgresql"
    / "006_neurosocial_friend_mutes.sql"
)


class PostgreSQLFriendMutesMigrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.sql = MIGRATION.read_text(encoding="utf-8").lower()

    def test_parent_schema_guard_precedes_table_creation(self):
        self.assertLess(self.sql.index("do $$"), self.sql.index("create table"))
        self.assertIn("friendships", self.sql)
        self.assertIn("friend_blocks", self.sql)
        self.assertIn("friend_requests", self.sql)
        self.assertIn("raise exception", self.sql)

    def test_mutes_are_directional_private_and_cascade_with_accounts(self):
        self.assertIn("muter_id text not null references users(id) on delete cascade", self.sql)
        self.assertIn("muted_id text not null references users(id) on delete cascade", self.sql)
        self.assertIn("primary key (muter_id, muted_id)", self.sql)
        self.assertIn("check (muter_id <> muted_id)", self.sql)

    def test_lookup_index_supports_reverse_pair_checks(self):
        self.assertIn(
            "create index if not exists ix_friend_mutes_muted",
            self.sql,
        )
        self.assertIn("on friend_mutes(muted_id, muter_id)", self.sql)

    def test_migration_does_not_mutate_existing_user_or_friend_data(self):
        for statement in ("alter table users", "insert into users", "update users",
                          "delete from users", "delete from friendships",
                          "delete from friend_requests"):
            self.assertNotIn(statement, self.sql)


if __name__ == "__main__":
    unittest.main()
