"""Contract tests for the PostgreSQL NeuroSocial mini-game migration."""

from pathlib import Path
import unittest


MIGRATION = (
    Path(__file__).resolve().parents[1]
    / "migrations"
    / "postgresql"
    / "002_neurosocial_friend_games.sql"
)


class PostgreSQLFriendGameMigrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.sql = MIGRATION.read_text(encoding="utf-8").lower()

    def test_migration_requires_parent_tables_before_creating_game_table(self):
        guard = self.sql.index("do $$")
        create = self.sql.index("create table")
        self.assertLess(guard, create)
        self.assertIn("users", self.sql[guard:create])
        self.assertIn("friendships", self.sql[guard:create])
        self.assertIn("friend_blocks", self.sql[guard:create])
        self.assertIn("raise exception", self.sql[guard:create])

    def test_challenges_are_private_to_two_distinct_active_schema_accounts(self):
        self.assertIn("challenger_id text not null references users(id) on delete cascade", self.sql)
        self.assertIn("opponent_id text not null references users(id) on delete cascade", self.sql)
        self.assertIn("check (challenger_id <> opponent_id)", self.sql)
        self.assertIn("challenge_data jsonb not null", self.sql)
        self.assertIn("opponent_challenge_data jsonb not null", self.sql)

    def test_game_types_status_and_scores_are_constrained(self):
        self.assertIn("check (game_type in ('memory_sequence', 'attention_search'))", self.sql)
        self.assertIn("check (status in ('pending', 'active', 'completed', 'declined'))", self.sql)
        self.assertIn("challenger_score is null or challenger_score >= 0", self.sql)
        self.assertIn("opponent_score is null or opponent_score >= 0", self.sql)

    def test_participant_and_pending_opponent_indexes_exist(self):
        self.assertIn("ix_friend_game_participants", self.sql)
        self.assertIn("ix_friend_game_pending_opponent", self.sql)
        self.assertIn("where status = 'pending'", self.sql)

    def test_migration_does_not_mutate_existing_user_records(self):
        for forbidden in ("alter table users", "insert into users", "update users", "delete from users"):
            with self.subTest(statement=forbidden):
                self.assertNotIn(forbidden, self.sql)


if __name__ == "__main__":
    unittest.main()
