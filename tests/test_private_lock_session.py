import unittest

from modules.private_lock_session import (
    locked_private_session,
    unlock_private_session,
    validate_private_session,
)


class PrivateLockSessionTests(unittest.TestCase):
    def setUp(self):
        self.record = unlock_private_session(7, "auth-session-A", now=100)

    def test_unlock_record_is_bound_to_user_and_auth_session(self):
        self.assertEqual(
            self.record,
            {
                "unlocked": True,
                "user_id": 7,
                "auth_session_id": "auth-session-A",
                "last_activity_at": 100.0,
            },
        )

    def test_valid_activity_refreshes_last_activity(self):
        valid, refreshed = validate_private_session(
            self.record, user_id=7, auth_session_id="auth-session-A",
            now=200, timeout_seconds=900,
        )
        self.assertTrue(valid)
        self.assertEqual(refreshed["last_activity_at"], 200.0)

    def test_unknown_record_fields_are_not_carried_forward(self):
        record = dict(self.record, unexpected_private_field="must-not-propagate")
        valid, refreshed = validate_private_session(
            record, user_id=7, auth_session_id="auth-session-A", now=110,
        )
        self.assertTrue(valid)
        self.assertEqual(
            set(refreshed),
            {"unlocked", "user_id", "auth_session_id", "last_activity_at"},
        )

    def test_custom_dict_subclasses_fail_closed(self):
        class UntrustedRecord(dict):
            def get(self, key, default=None):
                raise RuntimeError("custom mapping execution")

        valid, locked = validate_private_session(
            UntrustedRecord(self.record), user_id=7,
            auth_session_id="auth-session-A", now=110,
        )
        self.assertFalse(valid)
        self.assertEqual(locked, locked_private_session())

    def test_logout_or_missing_auth_session_fails_closed(self):
        valid, locked = validate_private_session(
            self.record, user_id=7, auth_session_id="", now=110,
        )
        self.assertFalse(valid)
        self.assertEqual(locked, locked_private_session())

    def test_account_switch_invalidates_private_session(self):
        valid, locked = validate_private_session(
            self.record, user_id=8, auth_session_id="auth-session-B", now=110,
        )
        self.assertFalse(valid)
        self.assertEqual(locked, locked_private_session())

    def test_auth_session_rotation_invalidates_private_session(self):
        valid, _ = validate_private_session(
            self.record, user_id=7, auth_session_id="auth-session-B", now=110,
        )
        self.assertFalse(valid)

    def test_user_binding_is_checked_even_when_auth_session_id_matches(self):
        valid, locked = validate_private_session(
            self.record, user_id=8, auth_session_id="auth-session-A", now=110,
        )
        self.assertFalse(valid)
        self.assertEqual(locked, locked_private_session())

    def test_session_expires_at_exact_timeout_boundary(self):
        valid, locked = validate_private_session(
            self.record, user_id=7, auth_session_id="auth-session-A",
            now=1000, timeout_seconds=900,
        )
        self.assertFalse(valid)
        self.assertEqual(locked, locked_private_session())

    def test_session_remains_valid_just_before_timeout_boundary(self):
        valid, refreshed = validate_private_session(
            self.record, user_id=7, auth_session_id="auth-session-A",
            now=999.999, timeout_seconds=900,
        )
        self.assertTrue(valid)
        self.assertEqual(refreshed["last_activity_at"], 999.999)

    def test_inactivity_timeout_locks_session_after_boundary(self):
        valid, locked = validate_private_session(
            self.record, user_id=7, auth_session_id="auth-session-A",
            now=1000.001, timeout_seconds=900,
        )
        self.assertFalse(valid)
        self.assertEqual(locked, locked_private_session())

    def test_clock_rollback_fails_closed(self):
        valid, _ = validate_private_session(
            self.record, user_id=7, auth_session_id="auth-session-A", now=99,
        )
        self.assertFalse(valid)

    def test_malformed_or_client_locked_records_fail_closed(self):
        for record in (None, {}, {"unlocked": False}, {"unlocked": True}):
            with self.subTest(record=record):
                valid, _ = validate_private_session(
                    record, user_id=7, auth_session_id="auth-session-A", now=110,
                )
                self.assertFalse(valid)

    def test_malformed_server_session_fields_fail_closed(self):
        malformed_records = (
            dict(self.record, user_id=True),
            dict(self.record, user_id=0),
            dict(self.record, auth_session_id=" auth-session-A"),
            dict(self.record, auth_session_id="auth-session-A "),
            dict(self.record, last_activity_at=True),
            dict(self.record, last_activity_at=float("nan")),
            dict(self.record, last_activity_at=-1),
        )
        for record in malformed_records:
            with self.subTest(record=record):
                valid, locked = validate_private_session(
                    record, user_id=7, auth_session_id="auth-session-A", now=110,
                )
                self.assertFalse(valid)
                self.assertEqual(locked, locked_private_session())

    def test_invalid_user_and_timeout_are_rejected(self):
        with self.assertRaises(ValueError):
            unlock_private_session(True, "auth-session-A", now=100)
        with self.assertRaises(ValueError):
            validate_private_session(
                self.record, user_id=7, auth_session_id="auth-session-A",
                now=100, timeout_seconds=0,
            )

    def test_scalar_subclasses_are_rejected_at_private_session_boundary(self):
        class HostileInt(int):
            def __lt__(self, other):
                raise RuntimeError("hostile integer comparison")

        class HostileString(str):
            def isprintable(self):
                raise RuntimeError("hostile string method")

        with self.assertRaises(ValueError):
            unlock_private_session(HostileInt(7), "auth-session-A", now=100)
        with self.assertRaises(ValueError):
            unlock_private_session(7, HostileString("auth-session-A"), now=100)
        with self.assertRaises(ValueError):
            validate_private_session(
                self.record, user_id=7, auth_session_id="auth-session-A",
                now=100, timeout_seconds=HostileInt(900),
            )

    def test_malformed_auth_session_references_are_rejected(self):
        for value in (None, "", "   ", "bad\nreference", "x" * 257, 123):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    unlock_private_session(7, value, now=100)
                valid, locked = validate_private_session(
                    self.record, user_id=7, auth_session_id=value, now=110,
                )
                self.assertFalse(valid)
                self.assertEqual(locked, locked_private_session())

    def test_locked_state_does_not_retain_identity(self):
        self.assertEqual(
            locked_private_session(),
            {
                "unlocked": False,
                "user_id": None,
                "auth_session_id": None,
                "last_activity_at": None,
            },
        )


if __name__ == "__main__":
    unittest.main()
