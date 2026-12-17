"""Security contract tests for the isolated PostgreSQL friend repository."""
import unittest
from unittest.mock import Mock
from modules.authenticated_context import AuthenticatedLegacyContext, PostgresAuthenticatedContext, from_server_current_user
from modules.postgres_neurosocial_identity import resolve_neurosocial_context
from modules.postgres_friend_repository import PostgresFriendRepository, PostgresFriendRepositoryError

def mapped_context(connection):
    connection.execute.return_value.fetchone.return_value = ("account-a",)
    legacy = from_server_current_user(lambda: {"id":"legacy-a","username":"a","email":"a@example.test","display_name":"A","role":"user"})
    return resolve_neurosocial_context(connection, legacy)

class PostgresFriendRepositoryTests(unittest.TestCase):
    def setUp(self):
        self.connection = Mock()
        self.repository = PostgresFriendRepository(self.connection)

    def test_rejects_legacy_and_browser_context(self):
        direct = AuthenticatedLegacyContext("legacy-a","a","a@example.test","A","user")
        for context in (direct, PostgresAuthenticatedContext("account-a", "legacy-a"), {"legacy_user_id":"legacy-a"}):
            with self.assertRaises(PostgresFriendRepositoryError):
                self.repository.send_friend_request(context, "account-b")
        self.connection.execute.assert_not_called()

    def test_rejects_self_request_after_mapping(self):
        context = mapped_context(self.connection)
        with self.assertRaises(PostgresFriendRepositoryError):
            self.repository.send_friend_request(context, "account-a")
        self.assertEqual(self.connection.execute.call_count, 1)

    def test_database_actor_is_mapped_postgres_id(self):
        context = mapped_context(self.connection)
        self.connection.execute.return_value.fetchall.return_value = [("account-a", True), ("account-b", True)]
        self.connection.execute.return_value.fetchone.return_value = (0,)
        with self.assertRaises(PostgresFriendRepositoryError):
            self.repository.send_friend_request(context, "account-b")
        lock_sql, lock_params = self.connection.execute.call_args_list[1].args
        self.assertIn("FOR UPDATE", lock_sql)
        self.assertEqual(set(lock_params[0]), {"account-a", "account-b"})

    def test_send_request_rejects_recipient_who_disabled_requests(self):
        context = mapped_context(self.connection)
        self.connection.reset_mock()
        lock_result = Mock()
        lock_result.fetchall.return_value = [("account-a", True), ("account-b", True)]
        rate_result = Mock()
        rate_result.fetchone.return_value = (0,)
        block_result = Mock()
        block_result.fetchone.return_value = None
        mute_result = Mock()
        mute_result.fetchone.return_value = None
        friendship_result = Mock()
        friendship_result.fetchone.return_value = None
        pending_result = Mock()
        pending_result.fetchone.return_value = None
        preference_result = Mock()
        preference_result.fetchone.return_value = (False,)
        self.connection.execute.side_effect = [
            lock_result, rate_result, block_result, mute_result,
            friendship_result, pending_result, preference_result,
        ]

        with self.assertRaisesRegex(
            PostgresFriendRepositoryError, "not accepting friend requests"
        ):
            self.repository.send_friend_request(context, "account-b")

        self.assertEqual(self.connection.execute.call_count, 7)

    def test_send_request_rejects_existing_friendship_without_inserting(self):
        context = mapped_context(self.connection)
        self.connection.reset_mock()
        lock_result = Mock()
        lock_result.fetchall.return_value = [("account-a", True), ("account-b", True)]
        rate_result = Mock()
        rate_result.fetchone.return_value = (0,)
        block_result = Mock()
        block_result.fetchone.return_value = None
        mute_result = Mock()
        mute_result.fetchone.return_value = None
        friendship_result = Mock()
        friendship_result.fetchone.return_value = (1,)
        self.connection.execute.side_effect = [
            lock_result, rate_result, block_result, mute_result, friendship_result,
        ]

        with self.assertRaisesRegex(PostgresFriendRepositoryError, "already friends"):
            self.repository.send_friend_request(context, "account-b")

        self.assertEqual(self.connection.execute.call_count, 5)

    def test_send_request_rejects_duplicate_pending_request_without_insert(self):
        context = mapped_context(self.connection)
        self.connection.reset_mock()
        lock_result = Mock()
        lock_result.fetchall.return_value = [("account-a", True), ("account-b", True)]
        rate_result = Mock()
        rate_result.fetchone.return_value = (0,)
        block_result = Mock()
        block_result.fetchone.return_value = None
        mute_result = Mock()
        mute_result.fetchone.return_value = None
        friendship_result = Mock()
        friendship_result.fetchone.return_value = None
        pending_result = Mock()
        pending_result.fetchone.return_value = (1,)
        self.connection.execute.side_effect = [
            lock_result, rate_result, block_result, mute_result,
            friendship_result, pending_result,
        ]

        with self.assertRaisesRegex(PostgresFriendRepositoryError, "already pending"):
            self.repository.send_friend_request(context, "account-b")

        self.assertEqual(self.connection.execute.call_count, 6)

    def test_accept_request_rejects_non_recipient_before_mutation(self):
        context = mapped_context(self.connection)
        self.connection.reset_mock()
        request_result = Mock()
        request_result.fetchone.return_value = ("account-b", "account-c")
        self.connection.execute.side_effect = [request_result]

        with self.assertRaisesRegex(PostgresFriendRepositoryError, "incoming request is unavailable"):
            self.repository.accept_friend_request(context, "request-123")

        self.assertEqual(self.connection.execute.call_count, 1)
        sql, params = self.connection.execute.call_args.args
        self.assertIn("status = 'pending'", sql)
        self.assertEqual(params, ("request-123",))

    def test_decline_request_is_scoped_to_authenticated_recipient(self):
        context = mapped_context(self.connection)
        self.connection.reset_mock()
        update_result = Mock()
        update_result.fetchone.return_value = None
        self.connection.execute.side_effect = [update_result]

        with self.assertRaisesRegex(PostgresFriendRepositoryError, "incoming request is unavailable"):
            self.repository.decline_friend_request(context, "request-123")

        sql, params = self.connection.execute.call_args.args
        self.assertIn("recipient_id = %s", sql)
        self.assertIn("status = 'pending'", sql)
        self.assertEqual(params, ("request-123", "account-a"))

    def test_accept_request_creates_friendship_for_authenticated_recipient(self):
        context = mapped_context(self.connection)
        self.connection.reset_mock()
        initial_request = Mock()
        initial_request.fetchone.return_value = ("account-b", "account-a")
        lock_result = Mock()
        lock_result.fetchall.return_value = [("account-a", True), ("account-b", True)]
        locked_request = Mock()
        locked_request.fetchone.return_value = ("account-b", "account-a")
        block_result = Mock()
        block_result.fetchone.return_value = None
        insert_friendship = Mock()
        accepted_result = Mock()
        accepted_result.fetchone.return_value = ("request-123",)
        self.connection.execute.side_effect = [
            initial_request, lock_result, locked_request, block_result,
            insert_friendship, accepted_result, Mock(),
        ]

        result = self.repository.accept_friend_request(context, "request-123")

        self.assertEqual(result, "request-123")
        statements = [call.args[0] for call in self.connection.execute.call_args_list]
        friendship_sql = next(sql for sql in statements if "INSERT INTO friendships" in sql)
        self.assertIn("ON CONFLICT", friendship_sql)
        accepted_sql = next(sql for sql in statements if "SET status = 'accepted'" in sql)
        self.assertIn("recipient_id = %s", accepted_sql)
        self.assertEqual(self.connection.execute.call_args_list[4].args[1], ("account-a", "account-b"))

    def test_cancel_request_is_scoped_to_authenticated_requester(self):
        context = mapped_context(self.connection)
        self.connection.reset_mock()
        update_result = Mock()
        update_result.fetchone.return_value = None
        self.connection.execute.side_effect = [update_result]

        with self.assertRaisesRegex(PostgresFriendRepositoryError, "outgoing request is unavailable"):
            self.repository.cancel_friend_request(context, "request-123")

        sql, params = self.connection.execute.call_args.args
        self.assertIn("requester_id = %s", sql)
        self.assertIn("status = 'pending'", sql)
        self.assertEqual(params, ("request-123", "account-a"))

    def test_cancel_request_updates_only_the_requesters_pending_request(self):
        context = mapped_context(self.connection)
        self.connection.reset_mock()
        update_result = Mock()
        update_result.fetchone.return_value = ("request-123",)
        self.connection.execute.side_effect = [update_result]

        self.assertEqual(
            self.repository.cancel_friend_request(context, "request-123"),
            "request-123",
        )

        sql, params = self.connection.execute.call_args.args
        self.assertIn("SET status = 'cancelled'", sql)
        self.assertIn("requester_id = %s", sql)
        self.assertIn("status = 'pending'", sql)
        self.assertEqual(params, ("request-123", "account-a"))

    def test_accept_request_rejects_blocked_pair_before_creating_friendship(self):
        context = mapped_context(self.connection)
        self.connection.reset_mock()
        initial_request = Mock()
        initial_request.fetchone.return_value = ("account-b", "account-a")
        lock_result = Mock()
        lock_result.fetchall.return_value = [("account-a", True), ("account-b", True)]
        locked_request = Mock()
        locked_request.fetchone.return_value = ("account-b", "account-a")
        blocked_result = Mock()
        blocked_result.fetchone.return_value = (1,)
        self.connection.execute.side_effect = [
            initial_request, lock_result, locked_request, blocked_result
        ]

        with self.assertRaisesRegex(
            PostgresFriendRepositoryError, "friend request is not available"
        ):
            self.repository.accept_friend_request(context, "request-123")

        statements = [call.args[0] for call in self.connection.execute.call_args_list]
        self.assertFalse(any("INSERT INTO friendships" in sql for sql in statements))
        self.assertEqual(self.connection.execute.call_count, 4)

    def test_search_candidates_exclude_muted_accounts_in_either_direction(self):
        context = mapped_context(self.connection)
        self.connection.reset_mock()
        lock_result = Mock()
        lock_result.fetchall.return_value = [("account-a", True)]
        search_result = Mock()
        search_result.fetchall.return_value = []
        self.connection.execute.side_effect = [lock_result, search_result]

        self.repository.search_friend_candidates(context, "member")

        sql, params = self.connection.execute.call_args_list[1].args
        self.assertIn("FROM friend_mutes", sql)
        self.assertIn("m.muter_id = %s AND m.muted_id = u.id", sql)
        self.assertIn("m.muter_id = u.id AND m.muted_id = %s", sql)
        self.assertEqual(params, (
            "account-a", "%member%", "%member%",
            "account-a", "account-a", "account-a", "account-a",
            "account-a", "account-a", "account-a", "account-a", 10,
        ))

    def test_mute_rejects_blocked_pair_and_does_not_insert(self):
        context = mapped_context(self.connection)
        self.connection.reset_mock()
        lock_result = Mock()
        lock_result.fetchall.return_value = [("account-a", True), ("account-b", True)]
        blocked_result = Mock()
        blocked_result.fetchone.return_value = (1,)
        self.connection.execute.side_effect = [lock_result, blocked_result]

        with self.assertRaisesRegex(PostgresFriendRepositoryError, "not available to mute"):
            self.repository.mute_user(context, "account-b")

        self.assertEqual(self.connection.execute.call_count, 2)

    def test_mute_insert_is_directional_and_list_is_owner_scoped(self):
        context = mapped_context(self.connection)
        self.connection.reset_mock()
        lock_result = Mock()
        lock_result.fetchall.return_value = [("account-a", True), ("account-b", True)]
        blocked_result = Mock()
        blocked_result.fetchone.return_value = None
        insert_result = Mock()
        self.connection.execute.side_effect = [lock_result, blocked_result, insert_result]

        self.assertTrue(self.repository.mute_user(context, "account-b"))

        insert_sql, insert_params = self.connection.execute.call_args_list[2].args
        self.assertIn("INSERT INTO friend_mutes(muter_id, muted_id)", insert_sql)
        self.assertEqual(insert_params, ("account-a", "account-b"))

    def test_mute_preserves_existing_friendship(self):
        context = mapped_context(self.connection)
        self.connection.reset_mock()
        lock_result = Mock()
        lock_result.fetchall.return_value = [("account-a", True), ("account-b", True)]
        blocked_result = Mock()
        blocked_result.fetchone.return_value = None
        insert_result = Mock()
        self.connection.execute.side_effect = [lock_result, blocked_result, insert_result]

        self.assertTrue(self.repository.mute_user(context, "account-b"))

        statements = [call.args[0] for call in self.connection.execute.call_args_list]
        self.assertFalse(any("DELETE FROM friendships" in sql for sql in statements))
        self.assertTrue(any("INSERT INTO friend_mutes" in sql for sql in statements))

    def test_unmute_rejects_a_mute_owned_by_another_account_or_missing(self):
        context = mapped_context(self.connection)
        self.connection.reset_mock()
        lock_result = Mock()
        lock_result.fetchall.return_value = [("account-a", True)]
        delete_result = Mock()
        delete_result.fetchone.return_value = None
        self.connection.execute.side_effect = [lock_result, delete_result]

        with self.assertRaisesRegex(PostgresFriendRepositoryError, "mute is unavailable"):
            self.repository.unmute_user(context, "account-b")

        sql, params = self.connection.execute.call_args_list[1].args
        self.assertIn("muter_id = %s AND muted_id = %s", sql)
        self.assertEqual(params, ("account-a", "account-b"))

    def test_incoming_requests_are_hidden_when_either_account_muted_the_other(self):
        context = mapped_context(self.connection)
        self.connection.reset_mock()
        lock_result = Mock()
        lock_result.fetchall.return_value = [("account-a", True)]
        query_result = Mock()
        query_result.fetchall.return_value = []
        self.connection.execute.side_effect = [lock_result, query_result]

        self.repository.list_incoming_requests(context)

        sql, params = self.connection.execute.call_args_list[1].args
        self.assertIn("FROM friend_mutes", sql)
        self.assertEqual(params, ("account-a",) * 5)

    def test_outgoing_requests_are_hidden_when_either_account_muted_the_other(self):
        context = mapped_context(self.connection)
        self.connection.reset_mock()
        lock_result = Mock()
        lock_result.fetchall.return_value = [("account-a", True)]
        query_result = Mock()
        query_result.fetchall.return_value = []
        self.connection.execute.side_effect = [lock_result, query_result]

        self.repository.list_outgoing_requests(context)

        sql, params = self.connection.execute.call_args_list[1].args
        self.assertIn("FROM friend_mutes", sql)
        self.assertIn("m.muter_id = %s AND m.muted_id = recipient.id", sql)
        self.assertIn("m.muter_id = recipient.id AND m.muted_id = %s", sql)
        self.assertEqual(params, ("account-a",) * 5)

    def test_send_request_rejects_pair_muted_in_either_direction(self):
        context = mapped_context(self.connection)
        self.connection.reset_mock()
        lock_result = Mock()
        lock_result.fetchall.return_value = [("account-a", True), ("account-b", True)]
        rate_result = Mock()
        rate_result.fetchone.return_value = (0,)
        block_result = Mock()
        block_result.fetchone.return_value = None
        mute_result = Mock()
        mute_result.fetchone.return_value = (1,)
        self.connection.execute.side_effect = [
            lock_result, rate_result, block_result, mute_result
        ]

        with self.assertRaisesRegex(
            PostgresFriendRepositoryError, "friend request is not available"
        ):
            self.repository.send_friend_request(context, "account-b")

        mute_sql, mute_params = self.connection.execute.call_args_list[3].args
        self.assertIn("FROM friend_mutes", mute_sql)
        self.assertEqual(
            mute_params, ("account-a", "account-b", "account-b", "account-a")
        )
        self.assertEqual(self.connection.execute.call_count, 4)

    def test_unmute_deletes_only_the_current_actors_directional_mute(self):
        context = mapped_context(self.connection)
        self.connection.reset_mock()
        lock_result = Mock()
        lock_result.fetchall.return_value = [("account-a", True)]
        delete_result = Mock()
        delete_result.fetchone.return_value = ("account-b",)
        self.connection.execute.side_effect = [lock_result, delete_result]

        self.assertTrue(self.repository.unmute_user(context, "account-b"))

        sql, params = self.connection.execute.call_args_list[1].args
        self.assertIn("DELETE FROM friend_mutes", sql)
        self.assertIn("muter_id = %s AND muted_id = %s", sql)
        self.assertEqual(params, ("account-a", "account-b"))

    def test_muted_account_list_is_scoped_to_current_actor(self):
        context = mapped_context(self.connection)
        self.connection.reset_mock()
        lock_result = Mock()
        lock_result.fetchall.return_value = [("account-a", True)]
        list_result = Mock()
        list_result.fetchall.return_value = [("account-b", "b", "B", "2026-01-01")]
        self.connection.execute.side_effect = [lock_result, list_result]

        rows = self.repository.list_muted_users(context)

        self.assertEqual(rows, [("account-b", "b", "B", "2026-01-01")])
        sql, params = self.connection.execute.call_args_list[1].args
        self.assertIn("WHERE m.muter_id = %s", sql)
        self.assertEqual(params, ("account-a",))

    def test_requires_connection(self):
        with self.assertRaises(PostgresFriendRepositoryError):
            PostgresFriendRepository(object())

    def test_block_cancels_pending_requests_and_active_game_sessions(self):
        context = mapped_context(self.connection)
        self.connection.reset_mock()
        lock_result = Mock()
        lock_result.fetchall.return_value = [("account-a", True), ("account-b", True)]
        self.connection.execute.side_effect = [lock_result, Mock(), Mock(), Mock(), Mock()]

        self.assertTrue(self.repository.block_user(context, "account-b"))

        statements = [call.args[0] for call in self.connection.execute.call_args_list]
        self.assertIn("FOR UPDATE", statements[0])
        request_cancel = next(sql for sql in statements if "UPDATE friend_requests" in sql)
        game_cancel = next(sql for sql in statements if "UPDATE friend_game_sessions" in sql)
        self.assertIn("SET status = 'cancelled'", request_cancel)
        self.assertIn("status = 'pending'", request_cancel)
        self.assertIn("SET status = 'cancelled'", game_cancel)
        self.assertIn("status IN ('pending', 'active')", game_cancel)
        self.assertEqual(self.connection.execute.call_args_list[0].args[1], (["account-a", "account-b"],))
        self.assertEqual(self.connection.execute.call_args_list[4].args[1], (
            "account-a", "account-b", "account-b", "account-a"
        ))

    def test_remove_friend_cancels_pending_and_active_game_sessions(self):
        context = mapped_context(self.connection)
        self.connection.reset_mock()
        lock_result = Mock()
        lock_result.fetchall.return_value = [("account-a", True), ("account-b", True)]
        delete_result = Mock()
        delete_result.fetchone.return_value = ("account-a",)
        self.connection.execute.side_effect = [lock_result, delete_result, Mock()]

        self.assertTrue(self.repository.remove_friend(context, "account-b"))

        statements = [call.args[0] for call in self.connection.execute.call_args_list]
        self.assertIn("FOR UPDATE", statements[0])
        self.assertIn("DELETE FROM friendships", statements[1])
        game_cancel = statements[2]
        self.assertIn("UPDATE friend_game_sessions", game_cancel)
        self.assertIn("SET status = 'cancelled'", game_cancel)
        self.assertIn("status IN ('pending', 'active')", game_cancel)
        self.assertEqual(self.connection.execute.call_args_list[2].args[1], (
            "account-a", "account-b", "account-b", "account-a"
        ))

if __name__ == "__main__":
    unittest.main()
