"""Tests for the isolated legacy-account friend graph store."""

import sqlite3
import unittest

from modules.authenticated_context import AuthenticatedLegacyContext, from_server_current_user
from modules.legacy_friend_store import (
    FriendStoreError,
    accept_friend_request,
    block_user,
    cancel_friend_request,
    decline_friend_request,
    get_request_preference,
    get_discovery_preference,
    init_friend_schema,
    list_friends,
    list_incoming_requests,
    list_blocked_users,
    list_muted_users,
    mute_user,
    unmute_user,
    list_outgoing_requests,
    remove_friend,
    report_user,
    list_pending_friend_reports,
    list_friend_report_history,
    list_pending_friend_report_appeals,
    list_friend_report_appeal_history,
    review_friend_report_appeal,
    submit_friend_report_appeal,
    review_friend_report,
    send_friend_request,
    set_request_preference,
    set_discovery_preference,
    search_friend_candidates,
    unblock_user,
)


class LegacyFriendStoreTests(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.db.execute(
            """
            CREATE TABLE users (
                id TEXT PRIMARY KEY,
                username TEXT NOT NULL DEFAULT '',
                display_name TEXT NOT NULL DEFAULT '',
                active INTEGER NOT NULL DEFAULT 1,
                role TEXT NOT NULL DEFAULT 'user'
            )
            """
        )
        self.db.executemany(
            "INSERT INTO users(id, username, display_name, active) VALUES (?, ?, ?, 1)",
            [
                ("user-a", "user-a", "User A"),
                ("user-b", "user-b", "User B"),
                ("user-c", "user-c", "User C"),
                ("inactive", "inactive", "Inactive"),
            ],
        )
        self.db.execute("UPDATE users SET active = 0 WHERE id = 'inactive'")
        self.db.execute("""
            CREATE TABLE staff_members (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id TEXT NOT NULL UNIQUE,
                role TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'active',
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
        """)
        self.db.execute(
            "INSERT INTO staff_members(user_id, role, status) VALUES ('user-c', 'Moderator', 'active')"
        )
        self.db.commit()
        init_friend_schema(self.db)
        self.a = from_server_current_user(lambda: {
            "id": "user-a", "username": "a", "email": "a@example.test",
            "display_name": "A", "role": "user",
        })
        self.b = from_server_current_user(lambda: {
            "id": "user-b", "username": "b", "email": "b@example.test",
            "display_name": "B", "role": "user",
        })
        self.c = from_server_current_user(lambda: {
            "id": "user-c", "username": "c", "email": "c@example.test",
            "display_name": "C", "role": "user",
        })

    def tearDown(self):
        self.db.close()

    def test_pending_report_queue_has_status_and_ordering_index(self):
        indexes = {
            row[1]
            for row in self.db.execute("PRAGMA index_list(friend_reports)").fetchall()
        }
        self.assertIn("ix_friend_reports_status_created", indexes)

        indexed_columns = [
            row[2]
            for row in self.db.execute(
                "PRAGMA index_info(ix_friend_reports_status_created)"
            ).fetchall()
        ]
        self.assertEqual(indexed_columns, ["status", "created_at", "id"])

    def test_request_send_and_lists_are_scoped_to_authenticated_account(self):
        send_friend_request(self.db, self.a, "user-b", "req-1")
        self.assertEqual([row[0] for row in list_outgoing_requests(self.db, self.a)], ["req-1"])
        self.assertEqual([row[0] for row in list_incoming_requests(self.db, self.b)], ["req-1"])
        self.assertEqual(list_incoming_requests(self.db, self.c), [])

    def test_request_preference_is_recipient_controlled(self):
        self.assertTrue(get_request_preference(self.db, self.b))
        set_request_preference(self.db, self.b, False)
        with self.assertRaises(FriendStoreError):
            send_friend_request(self.db, self.a, "user-b", "req-disabled")
        set_request_preference(self.db, self.b, True)
        send_friend_request(self.db, self.a, "user-b", "req-enabled")
        self.assertEqual(len(list_incoming_requests(self.db, self.b)), 1)

    def test_accept_is_recipient_only_and_creates_mutual_friendship(self):
        send_friend_request(self.db, self.a, "user-b", "req-accept")
        with self.assertRaises(FriendStoreError):
            accept_friend_request(self.db, self.a, "req-accept")
        self.assertTrue(accept_friend_request(self.db, self.b, "req-accept"))
        self.assertEqual([row[0] for row in list_friends(self.db, self.a)], ["user-b"])
        self.assertEqual([row[0] for row in list_friends(self.db, self.b)], ["user-a"])
        self.assertEqual(list_incoming_requests(self.db, self.b), [])

    def test_accept_rejects_request_from_account_deactivated_after_send(self):
        send_friend_request(self.db, self.a, "user-b", "req-inactive-sender")
        self.db.execute("UPDATE users SET active = 0 WHERE id = 'user-a'")
        self.db.commit()

        with self.assertRaises(FriendStoreError):
            accept_friend_request(self.db, self.b, "req-inactive-sender")

        self.assertEqual(
            self.db.execute(
                "SELECT status FROM friend_requests WHERE id = 'req-inactive-sender'"
            ).fetchone()[0],
            "pending",
        )
        self.assertEqual(
            self.db.execute("SELECT COUNT(*) FROM friendships").fetchone()[0],
            0,
        )
        self.assertFalse(self.db.in_transaction)

    def test_friends_list_hides_deactivated_accounts(self):
        self.db.execute(
            "INSERT INTO friendships(user_low_id, user_high_id) VALUES ('inactive', 'user-a')"
        )
        self.db.commit()

        self.assertEqual(list_friends(self.db, self.a), [])

    def test_decline_is_recipient_only(self):
        send_friend_request(self.db, self.a, "user-b", "req-decline")
        with self.assertRaises(FriendStoreError):
            decline_friend_request(self.db, self.a, "req-decline")
        decline_friend_request(self.db, self.b, "req-decline")
        self.assertEqual(list_incoming_requests(self.db, self.b), [])
        self.assertEqual(list_friends(self.db, self.a), [])

    def test_cancel_is_requester_only(self):
        send_friend_request(self.db, self.a, "user-b", "req-cancel")
        with self.assertRaises(FriendStoreError):
            cancel_friend_request(self.db, self.b, "req-cancel")
        cancel_friend_request(self.db, self.a, "req-cancel")
        self.assertEqual(list_incoming_requests(self.db, self.b), [])
        self.assertEqual(list_outgoing_requests(self.db, self.a), [])

    def test_self_unknown_and_inactive_recipients_are_rejected(self):
        with self.assertRaises(FriendStoreError):
            send_friend_request(self.db, self.a, "user-a", "req-self")
        with self.assertRaises(FriendStoreError):
            send_friend_request(self.db, self.a, "missing", "req-missing")
        with self.assertRaises(FriendStoreError):
            send_friend_request(self.db, self.a, "inactive", "req-inactive")

    def test_duplicate_pending_request_is_rejected(self):
        send_friend_request(self.db, self.a, "user-b", "req-first")
        with self.assertRaises(FriendStoreError):
            send_friend_request(self.db, self.a, "user-b", "req-second")

    def test_reciprocal_pending_friend_request_is_rejected(self):
        send_friend_request(self.db, self.a, "user-b", "req-a-to-b")
        with self.assertRaises(FriendStoreError):
            send_friend_request(self.db, self.b, "user-a", "req-b-to-a")
        self.assertEqual(
            [row[0] for row in list_incoming_requests(self.db, self.b)],
            ["req-a-to-b"],
        )
        self.assertEqual(
            [row[0] for row in list_outgoing_requests(self.db, self.a)],
            ["req-a-to-b"],
        )

    def test_incoming_requests_hide_deactivated_requesters(self):
        send_friend_request(self.db, self.a, "user-b", "inactive-incoming")
        self.db.execute("UPDATE users SET active = 0 WHERE id = 'user-a'")
        self.db.commit()
        self.assertEqual(list_incoming_requests(self.db, self.b), [])

    def test_outgoing_requests_hide_deactivated_recipients(self):
        send_friend_request(self.db, self.a, "user-b", "inactive-outgoing")
        self.db.execute("UPDATE users SET active = 0 WHERE id = 'user-b'")
        self.db.commit()
        self.assertEqual(list_outgoing_requests(self.db, self.a), [])

    def test_incoming_requests_hide_stale_records_after_either_side_blocks(self):
        self.db.execute(
            "INSERT INTO friend_requests(id, requester_id, recipient_id) VALUES ('stale-incoming', 'user-a', 'user-b')"
        )
        self.db.execute(
            "INSERT INTO friend_blocks(blocker_id, blocked_id) VALUES ('user-a', 'user-b')"
        )
        self.db.commit()
        self.assertEqual(list_incoming_requests(self.db, self.b), [])

    def test_outgoing_requests_hide_stale_records_after_either_side_blocks(self):
        self.db.execute(
            "INSERT INTO friend_requests(id, requester_id, recipient_id) VALUES ('stale-outgoing', 'user-a', 'user-b')"
        )
        self.db.execute(
            "INSERT INTO friend_blocks(blocker_id, blocked_id) VALUES ('user-b', 'user-a')"
        )
        self.db.commit()
        self.assertEqual(list_outgoing_requests(self.db, self.a), [])

    def test_block_removes_friendship_and_cancels_pending_requests(self):
        send_friend_request(self.db, self.a, "user-b", "req-block")
        accept_friend_request(self.db, self.b, "req-block")
        send_friend_request(self.db, self.a, "user-c", "req-pending")
        block_user(self.db, self.a, "user-b")
        self.assertEqual(list_friends(self.db, self.a), [])
        with self.assertRaises(FriendStoreError):
            send_friend_request(self.db, self.b, "user-a", "req-blocked")
        with self.assertRaises(FriendStoreError):
            send_friend_request(self.db, self.a, "user-b", "req-blocked-2")
        unblock_user(self.db, self.a, "user-b")
        send_friend_request(self.db, self.a, "user-b", "req-unblocked")

    def test_friends_list_hides_blocked_accounts_even_if_stale_friendship_remains(self):
        self.db.execute(
            "INSERT INTO friendships(user_low_id, user_high_id) VALUES ('user-a', 'user-b')"
        )
        self.db.execute(
            "INSERT INTO friend_blocks(blocker_id, blocked_id) VALUES ('user-b', 'user-a')"
        )
        self.db.commit()

        self.assertEqual(list_friends(self.db, self.a), [])
        self.assertEqual(list_friends(self.db, self.b), [])

    def test_block_cancels_requests_in_both_directions(self):
        send_friend_request(self.db, self.a, "user-b", "req-a-b")
        block_user(self.db, self.b, "user-a")
        self.assertEqual(list_incoming_requests(self.db, self.b), [])
        self.assertEqual(list_outgoing_requests(self.db, self.a), [])

    def test_remove_friend_only_removes_authenticated_users_pair(self):
        send_friend_request(self.db, self.a, "user-b", "req-remove-ab")
        accept_friend_request(self.db, self.b, "req-remove-ab")
        send_friend_request(self.db, self.a, "user-c", "req-remove-ac")
        accept_friend_request(self.db, self.c, "req-remove-ac")
        remove_friend(self.db, self.b, "user-a")
        self.assertEqual([row[0] for row in list_friends(self.db, self.a)], ["user-c"])
        with self.assertRaises(FriendStoreError):
            remove_friend(self.db, self.b, "user-c")

    def test_client_supplied_dictionary_is_not_an_authenticated_context(self):
        with self.assertRaises(FriendStoreError):
            list_friends(self.db, {"legacy_user_id": "user-a"})
        with self.assertRaises(FriendStoreError):
            send_friend_request(self.db, {"legacy_user_id": "user-a"}, "user-b", "bad-context")

    def test_directly_constructed_context_is_rejected_by_friend_store(self):
        forged = AuthenticatedLegacyContext(
            legacy_user_id="user-a", username="a", email="a@example.test",
            display_name="A", role="user",
        )
        with self.assertRaises(FriendStoreError):
            list_friends(self.db, forged)

    def test_friend_request_rate_limit_caps_daily_outgoing_requests(self):
        recipients = [(f"recipient-{index}", 1) for index in range(20)]
        self.db.executemany("INSERT INTO users(id, active) VALUES (?, ?)", recipients)
        self.db.commit()
        for index in range(20):
            send_friend_request(
                self.db, self.a, f"recipient-{index}", f"rate-{index}"
            )
        with self.assertRaises(FriendStoreError):
            send_friend_request(self.db, self.a, "user-b", "rate-over-limit")
        count = self.db.execute(
            "SELECT COUNT(*) FROM friend_request_events WHERE requester_id = 'user-a'"
        ).fetchone()[0]
        self.assertEqual(count, 20)

    def test_declined_friend_request_has_seven_day_resend_cooldown(self):
        send_friend_request(self.db, self.a, "user-b", "cooldown-first")
        decline_friend_request(self.db, self.b, "cooldown-first")

        with self.assertRaisesRegex(FriendStoreError, "Wait seven days"):
            send_friend_request(self.db, self.a, "user-b", "cooldown-second")

        self.assertEqual(
            self.db.execute(
                "SELECT COUNT(*) FROM friend_requests WHERE requester_id = 'user-a' AND recipient_id = 'user-b'"
            ).fetchone()[0],
            1,
        )
        self.assertFalse(self.db.in_transaction)

    def test_decline_cooldown_does_not_block_request_to_another_member(self):
        self.db.execute(
            "INSERT INTO users(id, username, display_name, active) VALUES ('user-d', 'user-d', 'User D', 1)"
        )
        self.db.commit()
        send_friend_request(self.db, self.a, "user-b", "cooldown-other-first")
        decline_friend_request(self.db, self.b, "cooldown-other-first")

        self.assertEqual(
            send_friend_request(self.db, self.a, "user-d", "cooldown-other-target"),
            "cooldown-other-target",
        )

    def test_friend_request_rate_limit_caps_daily_incoming_requests(self):
        senders = [(f"sender-{index}", f"sender-{index}", f"Sender {index}", 1)
                   for index in range(30)]
        self.db.executemany(
            "INSERT INTO users(id, username, display_name, active) VALUES (?, ?, ?, ?)",
            senders,
        )
        self.db.executemany(
            "INSERT INTO friend_request_events(id, requester_id, recipient_id) VALUES (?, ?, ?)",
            [(f"incoming-{index}", f"sender-{index}", "user-b") for index in range(30)],
        )
        self.db.commit()

        with self.assertRaisesRegex(FriendStoreError, "incoming friend request limit"):
            send_friend_request(self.db, self.a, "user-b", "incoming-over-limit")

        self.assertEqual(
            self.db.execute(
                "SELECT COUNT(*) FROM friend_requests WHERE recipient_id = 'user-b'"
            ).fetchone()[0],
            0,
        )
        self.assertFalse(self.db.in_transaction)

    def test_mute_hides_member_from_discovery_and_blocks_requests_both_ways(self):
        set_discovery_preference(self.db, self.b, True)
        self.assertEqual(
            [row[0] for row in search_friend_candidates(self.db, self.a, "user")],
            ["user-b"],
        )
        mute_user(self.db, self.a, "user-b")
        self.assertEqual(search_friend_candidates(self.db, self.a, "user"), [])
        with self.assertRaisesRegex(FriendStoreError, "not available"):
            send_friend_request(self.db, self.a, "user-b", "muted-outgoing")
        with self.assertRaisesRegex(FriendStoreError, "not available"):
            send_friend_request(self.db, self.b, "user-a", "muted-incoming")
        self.assertEqual([row[0] for row in list_muted_users(self.db, self.a)], ["user-b"])
        unmute_user(self.db, self.a, "user-b")
        self.assertEqual(
            [row[0] for row in search_friend_candidates(self.db, self.a, "user")],
            ["user-b"],
        )

    def test_mute_preserves_existing_friendship_until_explicit_removal(self):
        send_friend_request(self.db, self.a, "user-b", "mute-friendship-request")
        accept_friend_request(self.db, self.b, "mute-friendship-request")
        self.assertEqual([row[0] for row in list_friends(self.db, self.a)], ["user-b"])

        mute_user(self.db, self.a, "user-b")

        self.assertEqual([row[0] for row in list_friends(self.db, self.a)], ["user-b"])
        self.assertEqual([row[0] for row in list_muted_users(self.db, self.a)], ["user-b"])

        unmute_user(self.db, self.a, "user-b")
        self.assertEqual([row[0] for row in list_friends(self.db, self.a)], ["user-b"])

    def test_mute_hides_existing_pending_requests_from_both_request_lists(self):
        send_friend_request(self.db, self.a, "user-b", "mute-existing-pending")
        self.assertEqual(len(list_outgoing_requests(self.db, self.a)), 1)
        self.assertEqual(len(list_incoming_requests(self.db, self.b)), 1)

        mute_user(self.db, self.a, "user-b")

        self.assertEqual(list_outgoing_requests(self.db, self.a), [])
        self.assertEqual(list_incoming_requests(self.db, self.b), [])

    def test_mute_cannot_target_self_or_blocked_account(self):
        with self.assertRaises(FriendStoreError):
            mute_user(self.db, self.a, "user-a")
        block_user(self.db, self.a, "user-b")
        with self.assertRaisesRegex(FriendStoreError, "not available to mute"):
            mute_user(self.db, self.a, "user-b")

    def test_blocked_users_can_be_listed_and_unblocked(self):
        block_user(self.db, self.a, "user-b")
        self.assertEqual([row[0] for row in list_blocked_users(self.db, self.a)], ["user-b"])
        unblock_user(self.db, self.a, "user-b")
        self.assertEqual(list_blocked_users(self.db, self.a), [])

    def test_user_reports_use_limited_categories_and_private_storage(self):
        report_id = report_user(
            self.db, self.a, "user-b", "harassment", "Repeated unwanted messages"
        )
        row = self.db.execute(
            "SELECT reporter_id, reported_id, category, details, status FROM friend_reports WHERE id = ?",
            (report_id,),
        ).fetchone()
        self.assertEqual(
            row,
            ("user-a", "user-b", "harassment", "Repeated unwanted messages", "pending"),
        )
        with self.assertRaises(FriendStoreError):
            report_user(self.db, self.a, "user-b", "made_up_category")
        with self.assertRaises(FriendStoreError):
            report_user(self.db, self.a, "user-a", "spam")

    def test_non_moderator_cannot_list_or_review_reports(self):
        report_id = report_user(
            self.db, self.a, "user-b", "spam", "Suspicious repeated requests"
        )
        with self.assertRaisesRegex(FriendStoreError, "Moderator permission"):
            list_pending_friend_reports(self.db, self.a)
        with self.assertRaisesRegex(FriendStoreError, "Moderator permission"):
            review_friend_report(self.db, self.a, report_id, "actioned")

    def test_moderator_queues_hide_reports_and_appeals_involving_their_account(self):
        self.db.execute(
            "UPDATE staff_members SET role = 'Moderator', status = 'active' WHERE user_id = 'user-c'"
        )
        self.db.execute("UPDATE users SET role = 'owner' WHERE id = 'user-a'")
        self.db.commit()
        moderator = from_server_current_user(lambda: {
            "id": "user-c", "username": "c", "email": "c@example.test",
            "display_name": "User C", "role": "user",
        })

        own_report_id = report_user(self.db, moderator, "user-b", "harassment", "Report involving moderator")
        unrelated_report_id = report_user(self.db, self.a, "user-b", "spam", "Unrelated report")
        pending_ids = [row[0] for row in list_pending_friend_reports(self.db, moderator)]
        self.assertNotIn(own_report_id, pending_ids)
        self.assertIn(unrelated_report_id, pending_ids)

        # An owner reviews the moderator's report, after which the moderator appeals it.
        owner = from_server_current_user(lambda: {
            "id": "user-a", "username": "a", "email": "a@example.test",
            "display_name": "User A", "role": "owner",
        })
        review_friend_report(self.db, owner, own_report_id, "dismissed", "Initial review.")
        appeal_id = submit_friend_report_appeal(
            self.db, moderator, own_report_id, "I am appealing this decision."
        )
        pending_appeal_ids = [
            row[0] for row in list_pending_friend_report_appeals(self.db, moderator)
        ]
        self.assertNotIn(appeal_id, pending_appeal_ids)

        # The case remains pending; hiding it from the involved moderator does not delete it.
        self.assertEqual(
            self.db.execute(
                "SELECT status FROM friend_report_appeals WHERE id = ?", (appeal_id,)
            ).fetchone()[0],
            "pending",
        )

    def test_moderator_can_list_and_review_report_with_audit_event(self):
        self.db.execute("UPDATE staff_members SET role = 'Moderator', status = 'active' WHERE user_id = 'user-c'")
        self.db.commit()
        moderator = from_server_current_user(lambda: {
            "id": "user-c", "username": "c", "email": "c@example.test",
            "display_name": "User C", "role": "user",
        })
        report_id = report_user(
            self.db, self.a, "user-b", "harassment", "Repeated unwanted contact"
        )
        pending = list_pending_friend_reports(self.db, moderator)
        self.assertEqual([row[0] for row in pending], [report_id])

        self.assertTrue(
            review_friend_report(
                self.db, moderator, report_id, "reviewed", "Reviewed the evidence."
            )
        )
        self.assertEqual(
            self.db.execute(
                "SELECT status FROM friend_reports WHERE id = ?", (report_id,)
            ).fetchone()[0],
            "reviewed",
        )
        audit = self.db.execute(
            """
            SELECT report_id, moderator_id, decision, moderator_note
            FROM friend_report_moderation_events WHERE report_id = ?
            """,
            (report_id,),
        ).fetchone()
        self.assertEqual(
            audit, (report_id, "user-c", "reviewed", "Reviewed the evidence.")
        )
        with self.assertRaisesRegex(sqlite3.IntegrityError, "append-only"):
            self.db.execute(
                "UPDATE friend_report_moderation_events SET moderator_note = 'tampered' WHERE report_id = ?",
                (report_id,),
            )
        self.db.rollback()
        with self.assertRaisesRegex(sqlite3.IntegrityError, "append-only"):
            self.db.execute(
                "DELETE FROM friend_report_moderation_events WHERE report_id = ?",
                (report_id,),
            )
        self.db.rollback()
        self.assertEqual(list_pending_friend_reports(self.db, moderator), [])

    def test_appeal_reviewer_account_delete_preserves_appeal_audit_event(self):
        # The appeal row's reviewer FK is SET NULL; the audit event has no reviewer FK.
        self.db.execute("PRAGMA foreign_keys = ON")
        self.db.execute(
            "UPDATE staff_members SET role = 'Moderator', status = 'active' WHERE user_id = 'user-c'"
        )
        self.db.commit()
        moderator = from_server_current_user(lambda: {
            "id": "user-c", "username": "c", "email": "c@example.test",
            "display_name": "User C", "role": "user",
        })
        report_id = report_user(self.db, self.a, "user-b", "spam", "Appeal retention test")
        self.db.execute(
            "UPDATE friend_reports SET status = 'reviewed' WHERE id = ?", (report_id,)
        )
        self.db.commit()
        appeal_id = submit_friend_report_appeal(
            self.db, self.a, report_id, "Please reconsider this report."
        )
        self.assertTrue(
            review_friend_report_appeal(
                self.db, moderator, appeal_id, "accepted", "Appeal reviewed."
            )
        )

        self.db.execute("DELETE FROM users WHERE id = 'user-c'")
        self.db.commit()

        appeal = self.db.execute(
            "SELECT reviewer_id, status FROM friend_report_appeals WHERE id = ?",
            (appeal_id,),
        ).fetchone()
        self.assertEqual(appeal, (None, "accepted"))
        audit = self.db.execute(
            """
            SELECT appeal_id, report_id, reviewer_id, decision
            FROM friend_report_appeal_events WHERE appeal_id = ?
            """,
            (appeal_id,),
        ).fetchone()
        self.assertEqual(audit, (appeal_id, report_id, "user-c", "accepted"))

    def test_audit_history_limits_reject_invalid_values(self):
        self.db.execute(
            "UPDATE staff_members SET role = 'Moderator', status = 'active' WHERE user_id = 'user-c'"
        )
        self.db.commit()
        moderator = from_server_current_user(lambda: {
            "id": "user-c", "username": "c", "email": "c@example.test",
            "display_name": "User C", "role": "user",
        })

        for invalid_limit in (0, -1, 101, True, 1.5, "10", None):
            with self.subTest(function="moderation", limit=invalid_limit):
                with self.assertRaisesRegex(FriendStoreError, "Moderation history limit"):
                    list_friend_report_history(self.db, moderator, invalid_limit)
            with self.subTest(function="appeal", limit=invalid_limit):
                with self.assertRaisesRegex(FriendStoreError, "Appeal history limit"):
                    list_friend_report_appeal_history(self.db, moderator, invalid_limit)

        self.assertEqual(list_friend_report_history(self.db, moderator, 1), [])
        self.assertEqual(list_friend_report_appeal_history(self.db, moderator, 1), [])

    def test_revoked_moderator_cannot_review_pending_appeal(self):
        self.db.execute(
            "UPDATE staff_members SET role = 'Moderator', status = 'active' WHERE user_id = 'user-c'"
        )
        self.db.commit()
        moderator = from_server_current_user(lambda: {
            "id": "user-c", "username": "c", "email": "c@example.test",
            "display_name": "User C", "role": "user",
        })
        report_id = report_user(self.db, self.a, "user-b", "spam", "Appeal access test")
        review_friend_report(self.db, moderator, report_id, "reviewed")
        appeal_id = submit_friend_report_appeal(
            self.db, self.a, report_id, "Please reconsider this decision."
        )

        self.db.execute(
            "UPDATE staff_members SET status = 'revoked' WHERE user_id = 'user-c'"
        )
        self.db.commit()

        with self.assertRaisesRegex(FriendStoreError, "Moderator permission"):
            review_friend_report_appeal(
                self.db, moderator, appeal_id, "accepted", "Attempt after revocation."
            )
        self.assertEqual(
            self.db.execute(
                "SELECT status FROM friend_report_appeals WHERE id = ?", (appeal_id,)
            ).fetchone()[0],
            "pending",
        )
        self.assertEqual(
            self.db.execute(
                "SELECT COUNT(*) FROM friend_report_appeal_events WHERE appeal_id = ?",
                (appeal_id,),
            ).fetchone()[0],
            0,
        )

    def test_moderator_audit_history_is_limited_to_their_own_reviews(self):
        self.db.execute("UPDATE users SET role = 'owner' WHERE id = 'user-a'")
        self.db.execute(
            "INSERT INTO staff_members(user_id, role, status) VALUES ('user-b', 'Moderator', 'active')"
        )
        self.db.commit()
        owner = from_server_current_user(lambda: {
            "id": "user-a", "username": "a", "email": "a@example.test",
            "display_name": "User A", "role": "owner",
        })
        moderator_c = from_server_current_user(lambda: {
            "id": "user-c", "username": "c", "email": "c@example.test",
            "display_name": "User C", "role": "user",
        })
        moderator_b = from_server_current_user(lambda: {
            "id": "user-b", "username": "b", "email": "b@example.test",
            "display_name": "User B", "role": "user",
        })

        report_for_c = report_user(self.db, owner, "user-b", "spam", "Case reviewed by C")
        review_friend_report(self.db, moderator_c, report_for_c, "reviewed", "C note")
        appeal_for_c = submit_friend_report_appeal(self.db, owner, report_for_c, "Appeal for C")
        review_friend_report_appeal(self.db, moderator_c, appeal_for_c, "accepted", "C appeal note")

        report_for_b = report_user(self.db, owner, "user-c", "spam", "Case reviewed by B")
        review_friend_report(self.db, moderator_b, report_for_b, "reviewed", "B note")
        appeal_for_b = submit_friend_report_appeal(self.db, owner, report_for_b, "Appeal for B")
        review_friend_report_appeal(self.db, moderator_b, appeal_for_b, "accepted", "B appeal note")

        c_moderation = list_friend_report_history(self.db, moderator_c)
        b_moderation = list_friend_report_history(self.db, moderator_b)
        self.assertEqual([row[1] for row in c_moderation], [report_for_c])
        self.assertEqual([row[1] for row in b_moderation], [report_for_b])

        c_appeals = list_friend_report_appeal_history(self.db, moderator_c)
        b_appeals = list_friend_report_appeal_history(self.db, moderator_b)
        self.assertEqual([row[1] for row in c_appeals], [appeal_for_c])
        self.assertEqual([row[1] for row in b_appeals], [appeal_for_b])

        self.assertEqual(len(list_friend_report_history(self.db, owner)), 2)
        self.assertEqual(len(list_friend_report_appeal_history(self.db, owner)), 2)

    def test_revoked_moderator_cannot_read_moderation_or_appeal_audit_history(self):
        self.db.execute(
            "UPDATE staff_members SET role = 'Moderator', status = 'active' WHERE user_id = 'user-c'"
        )
        self.db.commit()
        moderator = from_server_current_user(lambda: {
            "id": "user-c", "username": "c", "email": "c@example.test",
            "display_name": "User C", "role": "user",
        })
        report_id = report_user(self.db, self.a, "user-b", "spam", "Access review test")
        review_friend_report(self.db, moderator, report_id, "reviewed")
        appeal_id = submit_friend_report_appeal(
            self.db, self.a, report_id, "Please reconsider."
        )
        review_friend_report_appeal(
            self.db, moderator, appeal_id, "accepted", "Reviewed."
        )

        # Revoking the persisted staff assignment must immediately remove access.
        self.db.execute(
            "UPDATE staff_members SET status = 'inactive' WHERE user_id = 'user-c'"
        )
        self.db.commit()

        with self.assertRaisesRegex(FriendStoreError, "Moderator permission"):
            list_friend_report_history(self.db, moderator)
        with self.assertRaisesRegex(FriendStoreError, "Moderator permission"):
            list_friend_report_appeal_history(self.db, moderator)

    def test_reporter_account_delete_preserves_appeal_audit_event(self):
        # Reporter deletion cascades through report and appeal rows, but not the audit event.
        self.db.execute("PRAGMA foreign_keys = ON")
        self.db.execute(
            "UPDATE staff_members SET role = 'Moderator', status = 'active' WHERE user_id = 'user-c'"
        )
        self.db.commit()
        moderator = from_server_current_user(lambda: {
            "id": "user-c", "username": "c", "email": "c@example.test",
            "display_name": "User C", "role": "user",
        })
        report_id = report_user(self.db, self.a, "user-b", "spam", "Appeal cascade test")
        self.db.execute(
            "UPDATE friend_reports SET status = 'reviewed' WHERE id = ?", (report_id,)
        )
        self.db.commit()
        appeal_id = submit_friend_report_appeal(
            self.db, self.a, report_id, "Please reconsider this report."
        )
        review_friend_report_appeal(
            self.db, moderator, appeal_id, "rejected", "Decision recorded."
        )

        self.db.execute("DELETE FROM users WHERE id = 'user-a'")
        self.db.commit()

        self.assertIsNone(
            self.db.execute(
                "SELECT id FROM friend_reports WHERE id = ?", (report_id,)
            ).fetchone()
        )
        self.assertIsNone(
            self.db.execute(
                "SELECT id FROM friend_report_appeals WHERE id = ?", (appeal_id,)
            ).fetchone()
        )
        audit = self.db.execute(
            """
            SELECT appeal_id, report_id, reviewer_id, decision
            FROM friend_report_appeal_events WHERE appeal_id = ?
            """,
            (appeal_id,),
        ).fetchone()
        self.assertEqual(audit, (appeal_id, report_id, "user-c", "rejected"))

    def test_reporter_account_delete_preserves_moderation_audit_event(self):
        # Report deletion cascades from its reporter, but the audit event has no report FK.
        self.db.execute("PRAGMA foreign_keys = ON")
        self.db.execute(
            "UPDATE staff_members SET role = 'Moderator', status = 'active' WHERE user_id = 'user-c'"
        )
        self.db.commit()
        moderator = from_server_current_user(lambda: {
            "id": "user-c", "username": "c", "email": "c@example.test",
            "display_name": "User C", "role": "user",
        })
        report_id = report_user(self.db, self.a, "user-b", "spam", "Retention test")
        review_friend_report(self.db, moderator, report_id, "reviewed")

        self.db.execute("DELETE FROM users WHERE id = 'user-a'")
        self.db.commit()

        self.assertIsNone(
            self.db.execute(
                "SELECT id FROM friend_reports WHERE id = ?", (report_id,)
            ).fetchone()
        )
        audit = self.db.execute(
            """
            SELECT report_id, moderator_id, decision
            FROM friend_report_moderation_events WHERE report_id = ?
            """,
            (report_id,),
        ).fetchone()
        self.assertEqual(audit, (report_id, "user-c", "reviewed"))

    def test_moderator_account_delete_is_blocked_by_append_only_audit_trigger(self):
        # Reproduce the current FK/trigger lifecycle conflict with FK checks enabled.
        self.db.execute("PRAGMA foreign_keys = ON")
        self.db.execute(
            "UPDATE staff_members SET role = 'Moderator', status = 'active' WHERE user_id = 'user-c'"
        )
        self.db.commit()
        moderator = from_server_current_user(lambda: {
            "id": "user-c", "username": "c", "email": "c@example.test",
            "display_name": "User C", "role": "user",
        })
        report_id = report_user(self.db, self.a, "user-b", "spam", "Lifecycle test")
        review_friend_report(self.db, moderator, report_id, "reviewed")

        with self.assertRaisesRegex(sqlite3.IntegrityError, "append-only"):
            self.db.execute("DELETE FROM users WHERE id = 'user-c'")
        self.db.rollback()

        self.assertEqual(
            self.db.execute("SELECT COUNT(*) FROM users WHERE id = 'user-c'").fetchone()[0],
            1,
        )
        self.assertEqual(
            self.db.execute(
                "SELECT COUNT(*) FROM friend_report_moderation_events WHERE report_id = ?",
                (report_id,),
            ).fetchone()[0],
            1,
        )

    def test_report_cannot_be_reviewed_twice_and_invalid_decisions_reject(self):
        self.db.execute("UPDATE staff_members SET role = 'Admin', status = 'active' WHERE user_id = 'user-c'")
        self.db.commit()
        moderator = from_server_current_user(lambda: {
            "id": "user-c", "username": "c", "email": "c@example.test",
            "display_name": "User C", "role": "user",
        })
        report_id = report_user(self.db, self.a, "user-b", "spam", "Spam")
        with self.assertRaises(FriendStoreError):
            review_friend_report(self.db, moderator, report_id, "ban")
        review_friend_report(self.db, moderator, report_id, "dismissed")
        with self.assertRaisesRegex(FriendStoreError, "no longer pending"):
            review_friend_report(self.db, moderator, report_id, "actioned")
        self.assertEqual(
            self.db.execute(
                "SELECT COUNT(*) FROM friend_report_moderation_events WHERE report_id = ?",
                (report_id,),
            ).fetchone()[0],
            1,
        )

    def test_moderator_cannot_action_reports_but_admin_can(self):
        moderator = from_server_current_user(lambda: {
            "id": "user-c", "username": "c", "email": "c@example.test",
            "display_name": "User C", "role": "moderator",
        })
        report_id = report_user(self.db, self.a, "user-b", "spam", "Spam")
        with self.assertRaisesRegex(FriendStoreError, "Only an owner or admin"):
            review_friend_report(self.db, moderator, report_id, "actioned")
        self.db.execute("UPDATE staff_members SET role = 'Admin', status = 'active' WHERE user_id = 'user-c'")
        self.db.commit()
        admin = from_server_current_user(lambda: {
            "id": "user-c", "username": "c", "email": "c@example.test",
            "display_name": "User C", "role": "user",
        })
        self.assertTrue(
            review_friend_report(self.db, admin, report_id, "actioned", "Admin action.")
        )

    def test_moderator_role_is_read_from_active_database_account_not_session_snapshot(self):
        self.db.execute("UPDATE staff_members SET role = 'Moderator', status = 'active' WHERE user_id = 'user-c'")
        self.db.commit()
        stale_user_context = from_server_current_user(lambda: {
            "id": "user-c", "username": "c", "email": "c@example.test",
            "display_name": "User C", "role": "user",
        })
        report_id = report_user(self.db, self.a, "user-b", "spam", "Role source test")
        self.assertTrue(list_pending_friend_reports(self.db, stale_user_context))

        self.db.execute("UPDATE staff_members SET status = 'revoked' WHERE user_id = 'user-c'")
        self.db.commit()
        with self.assertRaisesRegex(FriendStoreError, "Moderator permission"):
            list_pending_friend_reports(self.db, stale_user_context)

    def test_inactive_account_loses_moderator_access_immediately(self):
        self.db.execute("UPDATE staff_members SET role = 'Moderator', status = 'active' WHERE user_id = 'user-c'")
        self.db.commit()
        moderator = from_server_current_user(lambda: {
            "id": "user-c", "username": "c", "email": "c@example.test",
            "display_name": "User C", "role": "moderator",
        })
        self.db.execute("UPDATE users SET active = 0 WHERE id = 'user-c'")
        self.db.commit()
        with self.assertRaisesRegex(FriendStoreError, "Moderator permission"):
            list_pending_friend_reports(self.db, moderator)

    def test_moderator_cannot_review_report_involving_their_own_account(self):
        moderator = from_server_current_user(lambda: {
            "id": "user-c", "username": "c", "email": "c@example.test",
            "display_name": "User C", "role": "moderator",
        })
        report_id = report_user(self.db, self.a, "user-c", "harassment", "Report about C")
        with self.assertRaisesRegex(FriendStoreError, "involving your own account"):
            review_friend_report(self.db, moderator, report_id, "dismissed")
        self.assertEqual(
            self.db.execute(
                "SELECT status FROM friend_reports WHERE id = ?", (report_id,)
            ).fetchone()[0],
            "pending",
        )

    def test_moderation_history_is_available_to_moderators_and_audited(self):
        moderator = from_server_current_user(lambda: {
            "id": "user-c", "username": "c", "email": "c@example.test",
            "display_name": "User C", "role": "moderator",
        })
        report_id = report_user(self.db, self.a, "user-b", "spam", "History test")
        review_friend_report(self.db, moderator, report_id, "reviewed", "Checked evidence.")
        history = list_friend_report_history(self.db, moderator)
        self.assertEqual(len(history), 1)
        self.assertEqual(history[0][1], report_id)
        self.assertEqual(history[0][3], "reviewed")
        self.assertEqual(history[0][4], "Checked evidence.")
        with self.assertRaisesRegex(FriendStoreError, "Moderator permission"):
            list_friend_report_history(self.db, self.a)

    def test_report_participant_can_submit_one_appeal_after_review(self):
        moderator = from_server_current_user(lambda: {
            "id": "user-c", "username": "c", "email": "c@example.test",
            "display_name": "User C", "role": "moderator",
        })
        report_id = report_user(self.db, self.a, "user-b", "spam", "Report details")
        review_friend_report(self.db, moderator, report_id, "dismissed", "Insufficient evidence.")
        appeal_id = submit_friend_report_appeal(
            self.db, self.a, report_id, "I have additional context to provide."
        )
        with self.assertRaisesRegex(FriendStoreError, "already been submitted"):
            submit_friend_report_appeal(self.db, self.a, report_id, "Second appeal")
        self.assertEqual(
            self.db.execute(
                "SELECT status FROM friend_report_appeals WHERE id = ?", (appeal_id,)
            ).fetchone()[0],
            "pending",
        )

    def test_non_participant_cannot_appeal_and_pending_report_cannot_be_appealed(self):
        report_id = report_user(self.db, self.a, "user-b", "spam", "Report details")
        with self.assertRaisesRegex(FriendStoreError, "cannot be appealed yet"):
            submit_friend_report_appeal(self.db, self.a, report_id, "More context")
        with self.assertRaisesRegex(FriendStoreError, "only a report involving"):
            submit_friend_report_appeal(self.db, self.c, report_id, "Not my report")

    def test_moderator_can_review_appeal_but_involved_account_cannot(self):
        moderator = from_server_current_user(lambda: {
            "id": "user-c", "username": "c", "email": "c@example.test",
            "display_name": "User C", "role": "moderator",
        })
        report_id = report_user(self.db, self.a, "user-b", "harassment", "Report details")
        review_friend_report(self.db, moderator, report_id, "reviewed")
        appeal_id = submit_friend_report_appeal(self.db, self.a, report_id, "Additional context")
        self.db.execute(
            "INSERT INTO staff_members(user_id, role, status) VALUES ('user-a', 'Moderator', 'active')"
        )
        self.db.commit()
        involved_moderator = from_server_current_user(lambda: {
            "id": "user-a", "username": "a", "email": "a@example.test",
            "display_name": "User A", "role": "user",
        })
        with self.assertRaisesRegex(FriendStoreError, "involving your own account"):
            review_friend_report_appeal(self.db, involved_moderator, appeal_id, "accepted")
        pending = list_pending_friend_report_appeals(self.db, moderator)
        self.assertEqual([row[0] for row in pending], [appeal_id])
        self.assertTrue(
            review_friend_report_appeal(
                self.db, moderator, appeal_id, "accepted", "Appeal reviewed."
            )
        )
        row = self.db.execute(
            "SELECT status, reviewer_id, reviewer_note, reviewed_at "
            "FROM friend_report_appeals WHERE id = ?", (appeal_id,)
        ).fetchone()
        self.assertEqual(row[:3], ("accepted", "user-c", "Appeal reviewed."))
        self.assertIsNotNone(row[3])
        self.assertEqual(list_pending_friend_report_appeals(self.db, moderator), [])
        history = list_friend_report_appeal_history(self.db, moderator)
        self.assertEqual(len(history), 1)
        self.assertEqual(history[0][1:6], (
            appeal_id, report_id, "user-c", "accepted", "Appeal reviewed."
        ))
        with self.assertRaisesRegex(sqlite3.IntegrityError, "append-only"):
            self.db.execute(
                "UPDATE friend_report_appeal_events SET reviewer_note = 'tampered' WHERE appeal_id = ?",
                (appeal_id,),
            )
        # SQLite leaves the connection in a transaction after a statement-level
        # trigger abort. Roll it back before exercising the next store operation.
        self.db.rollback()
        with self.assertRaisesRegex(sqlite3.IntegrityError, "append-only"):
            self.db.execute(
                "DELETE FROM friend_report_appeal_events WHERE appeal_id = ?",
                (appeal_id,),
            )
        self.db.rollback()
        with self.assertRaisesRegex(FriendStoreError, "Moderator permission"):
            list_friend_report_appeal_history(self.db, self.b)
        with self.assertRaisesRegex(FriendStoreError, "no longer pending"):
            review_friend_report_appeal(self.db, moderator, appeal_id, "rejected")

    def test_report_details_are_bounded_and_daily_reports_are_limited(self):
        with self.assertRaises(FriendStoreError):
            report_user(self.db, self.a, "user-b", "other", "x" * 501)
        for index in range(5):
            report_user(self.db, self.a, "user-b", "spam", f"report {index}")
        with self.assertRaises(FriendStoreError):
            report_user(self.db, self.a, "user-c", "other", "sixth report")

    def test_friend_discovery_is_opt_in_and_respects_request_preference(self):
        self.assertFalse(get_discovery_preference(self.db, self.b))
        self.assertEqual(search_friend_candidates(self.db, self.a, "user"), [])
        set_discovery_preference(self.db, self.b, True)
        self.assertEqual([row[0] for row in search_friend_candidates(self.db, self.a, "user")], ["user-b"])
        set_request_preference(self.db, self.b, False)
        self.assertEqual(search_friend_candidates(self.db, self.a, "user"), [])
        self.assertFalse(get_discovery_preference(self.db, self.c))
        set_discovery_preference(self.db, self.c, True)
        self.assertEqual(
            [row[0] for row in search_friend_candidates(self.db, self.a, "user")],
            ["user-c"],
        )

    def test_friend_discovery_excludes_blocked_friends_and_pending_requests(self):
        set_discovery_preference(self.db, self.b, True)
        block_user(self.db, self.a, "user-b")
        self.assertEqual(search_friend_candidates(self.db, self.a, "user"), [])
        unblock_user(self.db, self.a, "user-b")
        send_friend_request(self.db, self.a, "user-b", "discover-pending")
        self.assertEqual(search_friend_candidates(self.db, self.a, "user"), [])
        decline_friend_request(self.db, self.b, "discover-pending")
        self.assertEqual(
            [row[0] for row in search_friend_candidates(self.db, self.a, "user")],
            ["user-b"],
        )

    def test_friend_discovery_hides_member_who_blocked_searching_account(self):
        set_discovery_preference(self.db, self.b, True)
        block_user(self.db, self.b, "user-a")
        self.assertEqual(search_friend_candidates(self.db, self.a, "user"), [])

    def test_friend_discovery_excludes_accounts_deactivated_after_opt_in(self):
        set_discovery_preference(self.db, self.b, True)
        self.assertEqual(
            [row[0] for row in search_friend_candidates(self.db, self.a, "user")],
            ["user-b"],
        )
        self.db.execute("UPDATE users SET active = 0 WHERE id = 'user-b'")
        self.db.commit()
        self.assertEqual(search_friend_candidates(self.db, self.a, "user"), [])

    def test_friend_discovery_treats_like_wildcards_as_literal_text(self):
        set_discovery_preference(self.db, self.b, True)
        set_discovery_preference(self.db, self.c, True)
        self.assertEqual(search_friend_candidates(self.db, self.a, "%%"), [])
        self.assertEqual(search_friend_candidates(self.db, self.a, "__"), [])

    def test_friend_discovery_validates_query_and_limit(self):
        with self.assertRaises(FriendStoreError):
            search_friend_candidates(self.db, self.a, "a")
        with self.assertRaises(FriendStoreError):
            search_friend_candidates(self.db, self.a, "x" * 65)
        with self.assertRaises(FriendStoreError):
            search_friend_candidates(self.db, self.a, "user", 21)

    def test_discoverability_column_is_added_to_existing_friend_preference_table(self):
        connection = sqlite3.connect(":memory:")
        try:
            connection.execute(
                "CREATE TABLE users (id TEXT PRIMARY KEY, active INTEGER NOT NULL DEFAULT 1)"
            )
            connection.execute(
                """
                CREATE TABLE friend_request_preferences (
                    user_id TEXT PRIMARY KEY,
                    allow_requests INTEGER NOT NULL DEFAULT 1,
                    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                )
                """
            )
            connection.execute(
                "INSERT INTO users(id, active) VALUES ('legacy', 1)"
            )
            connection.execute(
                "INSERT INTO friend_request_preferences(user_id, allow_requests) VALUES ('legacy', 1)"
            )
            connection.commit()
            init_friend_schema(connection)
            columns = {
                row[1] for row in connection.execute(
                    "PRAGMA table_info(friend_request_preferences)"
                ).fetchall()
            }
            self.assertIn("discoverable", columns)
            self.assertEqual(
                connection.execute(
                    "SELECT discoverable FROM friend_request_preferences WHERE user_id = 'legacy'"
                ).fetchone()[0],
                0,
            )
        finally:
            connection.close()

    def test_invalid_preference_type_is_rejected(self):
        with self.assertRaises(FriendStoreError):
            set_request_preference(self.db, self.a, 1)


    def test_discovery_opt_out_takes_effect_immediately_for_other_members(self):
        set_discovery_preference(self.db, self.b, True)
        self.assertEqual(
            [row[0] for row in search_friend_candidates(self.db, self.a, "user")],
            ["user-b"],
        )

        # The member can withdraw discoverability without deleting the account.
        set_discovery_preference(self.db, self.b, False)

        self.assertFalse(get_discovery_preference(self.db, self.b))
        self.assertEqual(search_friend_candidates(self.db, self.a, "user"), [])



    def test_friend_discovery_search_is_rate_limited_per_authenticated_account(self):
        for index in range(60):
            search_friend_candidates(self.db, self.a, "user")

        with self.assertRaisesRegex(FriendStoreError, "search limit"):
            search_friend_candidates(self.db, self.a, "user")

        self.assertEqual(
            self.db.execute(
                "SELECT COUNT(*) FROM friend_discovery_search_events WHERE user_id = 'user-a'"
            ).fetchone()[0],
            60,
        )

    def test_friend_discovery_search_rate_limit_is_isolated_between_accounts(self):
        for index in range(60):
            search_friend_candidates(self.db, self.a, "user")

        # A different authenticated account has its own independent quota.
        self.assertEqual(search_friend_candidates(self.db, self.b, "user"), [])


if __name__ == "__main__":
    unittest.main()
