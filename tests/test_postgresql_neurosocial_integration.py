"""Disposable PostgreSQL integration tests for the NeuroSocial repositories.

Only runs when NEUROLENS_TEST_POSTGRES_DSN is explicitly supplied. Each test
creates a random schema, uses synthetic accounts, and drops that schema.
"""

import os
from pathlib import Path
import unittest
import uuid

try:
    import psycopg
    from psycopg import sql
except ImportError:  # pragma: no cover - exercised only in configured CI
    psycopg = None
    sql = None

from modules.authenticated_context import from_server_current_user
from modules.postgres_friend_repository import PostgresFriendRepository
from modules.postgres_friend_game_repository import PostgresFriendGameRepository


ROOT = Path(__file__).resolve().parents[1]
MIGRATIONS = (
    ROOT / "migrations/postgresql/001_neurosocial_friend_graph.sql",
    ROOT / "migrations/postgresql/002_neurosocial_friend_games.sql",
)


@unittest.skipUnless(
    os.environ.get("NEUROLENS_TEST_POSTGRES_DSN") and psycopg,
    "Set NEUROLENS_TEST_POSTGRES_DSN and install psycopg to run disposable PostgreSQL integration tests.",
)
class PostgreSQLNeuroSocialIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.admin = psycopg.connect(os.environ["NEUROLENS_TEST_POSTGRES_DSN"], autocommit=True)
        self.schema = "nl_test_" + uuid.uuid4().hex
        self.admin.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(self.schema)))
        self.connection = psycopg.connect(os.environ["NEUROLENS_TEST_POSTGRES_DSN"])
        self.connection.execute(
            sql.SQL("SET search_path TO {}").format(sql.Identifier(self.schema))
        )
        self.connection.execute(
            """
            CREATE TABLE users (
                id TEXT PRIMARY KEY,
                active BOOLEAN NOT NULL DEFAULT TRUE,
                username TEXT NOT NULL,
                display_name TEXT NOT NULL
            )
            """
        )
        self.connection.execute(
            """
            INSERT INTO users(id, username, display_name)
            VALUES ('account-a', 'alpha', 'Alpha'), ('account-b', 'bravo', 'Bravo'),
                   ('account-c', 'charlie', 'Charlie')
            """
        )
        for migration in MIGRATIONS:
            self.connection.execute(migration.read_text(encoding="utf-8"))
        self.connection.commit()

    def tearDown(self):
        if getattr(self, "connection", None):
            self.connection.rollback()
            self.connection.close()
        if getattr(self, "admin", None):
            self.admin.execute(
                sql.SQL("DROP SCHEMA IF EXISTS {} CASCADE").format(sql.Identifier(self.schema))
            )
            self.admin.close()

    @staticmethod
    def context(account_id):
        return from_server_current_user(lambda: {
            "id": account_id,
            "username": account_id,
            "email": account_id + "@example.test",
            "display_name": account_id,
            "role": "user",
        })

    def test_friend_request_acceptance_listing_and_block_revocation(self):
        repository = PostgresFriendRepository(self.connection)
        request_id = repository.send_friend_request(self.context("account-a"), "account-b")
        self.connection.commit()
        repository.accept_friend_request(self.context("account-b"), request_id)
        self.connection.commit()
        friends = repository.list_friends(self.context("account-a"))
        self.assertEqual([row[0] for row in friends], ["account-b"])
        repository.block_user(self.context("account-a"), "account-b")
        self.connection.commit()
        self.assertEqual(repository.list_friends(self.context("account-a")), [])
        self.assertTrue(repository.list_blocked_users(self.context("account-a")))

    def test_game_challenge_is_private_until_accepted_and_scores_are_server_computed(self):
        friends = PostgresFriendRepository(self.connection)
        request_id = friends.send_friend_request(self.context("account-a"), "account-b")
        self.connection.commit()
        friends.accept_friend_request(self.context("account-b"), request_id)
        self.connection.commit()

        games = PostgresFriendGameRepository(self.connection)
        game_id = games.create_challenge(
            self.context("account-a"), "account-b", "memory_sequence"
        )
        self.connection.commit()
        pending_view = games.get_session(self.context("account-b"), game_id)
        self.assertIsNone(pending_view["challenge"])
        games.accept_challenge(self.context("account-b"), game_id)
        self.connection.commit()
        self.assertEqual(
            [item["id"] for item in games.list_sessions(self.context("account-a"), "active")],
            [game_id],
        )
        self.assertEqual(
            [item["id"] for item in games.list_sessions(self.context("account-a"))],
            [game_id],
        )

        challenge_a = games.get_session(self.context("account-a"), game_id)["challenge"]
        challenge_b = games.get_session(self.context("account-b"), game_id)["challenge"]
        self.assertNotEqual(challenge_a["sequence"], challenge_b["sequence"])
        score_a = games.submit_answer(
            self.context("account-a"), game_id, challenge_a["sequence"]
        )
        self.connection.commit()
        self.assertEqual(score_a, 6)
        score_b = games.submit_answer(
            self.context("account-b"), game_id, challenge_b["sequence"]
        )
        self.connection.commit()
        self.assertEqual(score_b, 6)
        self.assertEqual(
            games.get_session(self.context("account-a"), game_id)["status"],
            "completed",
        )

    def test_friend_search_treats_like_wildcards_as_literal_text(self):
        self.connection.execute(
            "UPDATE users SET username = %s WHERE id = %s",
            ("bravo%_!special", "account-b"),
        )
        self.connection.execute(
            """
            INSERT INTO friend_request_preferences(user_id, allow_requests, discoverable)
            VALUES (%s, TRUE, TRUE)
            """,
            ("account-b",),
        )
        self.connection.commit()

        repository = PostgresFriendRepository(self.connection)
        matches = repository.search_friend_candidates(self.context("account-a"), "%_!")
        self.assertEqual([row[0] for row in matches], ["account-b"])

    def test_cross_account_game_session_access_is_denied(self):
        friends = PostgresFriendRepository(self.connection)
        request_id = friends.send_friend_request(self.context("account-a"), "account-b")
        self.connection.commit()
        friends.accept_friend_request(self.context("account-b"), request_id)
        self.connection.commit()
        games = PostgresFriendGameRepository(self.connection)
        game_id = games.create_challenge(
            self.context("account-a"), "account-b", "attention_search"
        )
        self.connection.commit()
        with self.assertRaises(ValueError):
            games.get_session(self.context("account-c"), game_id)


if __name__ == "__main__":
    unittest.main()
