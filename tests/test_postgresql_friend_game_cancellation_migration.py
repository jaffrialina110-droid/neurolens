"""Contract tests for the guarded PostgreSQL game-cancellation migration."""

from pathlib import Path
import unittest


MIGRATION = (
    Path(__file__).resolve().parents[1]
    / "migrations"
    / "postgresql"
    / "003_neurosocial_blocked_game_cancellation.sql"
)


class PostgreSQLFriendGameCancellationMigrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.sql = MIGRATION.read_text(encoding="utf-8").lower()

    def test_migration_requires_the_existing_game_sessions_table(self):
        guard = self.sql.index("do $$")
        alter = self.sql.index("alter table")
        self.assertLess(guard, alter)
        self.assertIn("friend_game_sessions", self.sql[guard:alter])
        self.assertIn("raise exception", self.sql[guard:alter])

    def test_cancelled_is_an_allowed_terminal_game_status(self):
        self.assertIn(
            "check (status in ('pending', 'active', 'completed', 'declined', 'cancelled'))",
            self.sql,
        )

    def test_cancelled_participant_index_is_partial(self):
        self.assertIn("ix_friend_game_cancelled_participants", self.sql)
        self.assertIn("where status = 'cancelled'", self.sql)

    def test_migration_does_not_mutate_users_or_game_rows(self):
        for forbidden in (
            "alter table users",
            "insert into users",
            "update users",
            "delete from users",
            "update friend_game_sessions",
            "delete from friend_game_sessions",
        ):
            with self.subTest(statement=forbidden):
                self.assertNotIn(forbidden, self.sql)


if __name__ == "__main__":
    unittest.main()
