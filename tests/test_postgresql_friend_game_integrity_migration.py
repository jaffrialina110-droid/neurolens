"""Contract tests for PostgreSQL friend mini-game integrity migration 007."""

from pathlib import Path
import unittest


MIGRATION = (
    Path(__file__).resolve().parents[1]
    / "migrations"
    / "postgresql"
    / "007_neurosocial_friend_game_integrity.sql"
)


class PostgreSQLFriendGameIntegrityMigrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.sql = MIGRATION.read_text(encoding="utf-8").lower()

    def test_migration_guards_required_game_table(self):
        guard = self.sql.index("do $$")
        alter = self.sql.index("alter table")
        self.assertLess(guard, alter)
        self.assertIn("friend_game_sessions", self.sql[guard:alter])
        self.assertIn("raise exception", self.sql[guard:alter])

    def test_opponent_payload_is_required_and_both_payloads_are_objects(self):
        self.assertIn("alter column opponent_challenge_data set not null", self.sql)
        self.assertIn("jsonb_typeof(challenge_data) = 'object'", self.sql)
        self.assertIn("jsonb_typeof(opponent_challenge_data) = 'object'", self.sql)

    def test_completed_status_requires_both_scores(self):
        self.assertIn("status = 'completed'", self.sql)
        self.assertIn("challenger_score is not null", self.sql)
        self.assertIn("opponent_score is not null", self.sql)
        self.assertIn("status <> 'completed'", self.sql)

    def test_migration_does_not_mutate_user_or_game_records(self):
        for forbidden in (
            "insert into users",
            "update users",
            "delete from users",
            "insert into friend_game_sessions",
            "update friend_game_sessions",
            "delete from friend_game_sessions",
        ):
            with self.subTest(statement=forbidden):
                self.assertNotIn(forbidden, self.sql)


if __name__ == "__main__":
    unittest.main()
