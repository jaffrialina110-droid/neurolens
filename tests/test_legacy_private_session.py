import unittest

from modules.legacy_private_session import (
    private_session_expired,
    private_timeout_seconds,
    valid_private_pin,
)


class LegacyPrivateSessionExpiryTests(unittest.TestCase):
    def test_remains_active_just_before_ten_minute_boundary(self):
        self.assertFalse(private_session_expired(599.999, 600))

    def test_expires_at_exact_ten_minute_boundary(self):
        self.assertTrue(private_session_expired(600, 600))

    def test_expires_after_ten_minute_boundary(self):
        self.assertTrue(private_session_expired(600.001, 600))

    def test_clock_rollback_fails_closed(self):
        self.assertTrue(private_session_expired(-0.001, 600))

    def test_timeout_minutes_are_converted_safely(self):
        self.assertEqual(private_timeout_seconds(10), 600)
        self.assertEqual(private_timeout_seconds(0.5), 30)

    def test_invalid_timeout_minutes_are_rejected(self):
        for value in (0, -1, True, False, None, "10", float("nan"), float("inf")):
            with self.subTest(value=value):
                self.assertIsNone(private_timeout_seconds(value))

    def test_private_pin_validation_accepts_only_six_to_twelve_ascii_digits(self):
        for value in ("123456", "000000", "123456789012"):
            with self.subTest(value=value):
                self.assertTrue(valid_private_pin(value))

    def test_private_pin_validation_rejects_malformed_values(self):
        for value in (None, 123456, True, "", "12345", "1234567890123", "１２３４５６", "12345a"):
            with self.subTest(value=value):
                self.assertFalse(valid_private_pin(value))

    def test_invalid_values_fail_closed(self):
        for elapsed, timeout in ((True, 600), (1, False), (float('nan'), 600), (1, 0), (1, -1), ('1', 600)):
            with self.subTest(elapsed=elapsed, timeout=timeout):
                self.assertTrue(private_session_expired(elapsed, timeout))


from datetime import datetime, timedelta
from modules.legacy_private_session import (
    private_lockout_active,
    record_private_pin_failure,
)


class LegacyPrivateLockoutPolicyTests(unittest.TestCase):
    def setUp(self):
        self.now = datetime(2026, 11, 30, 6, 30, 0)

    def test_first_four_failures_do_not_lock(self):
        for current in range(4):
            attempts, lock_until = record_private_pin_failure(current, self.now)
            self.assertEqual(attempts, current + 1)
            self.assertIsNone(lock_until)

    def test_fifth_failure_starts_five_minute_lock(self):
        attempts, lock_until = record_private_pin_failure(4, self.now)
        self.assertEqual(attempts, 5)
        self.assertEqual(lock_until, self.now + timedelta(minutes=5))

    def test_lock_is_active_before_expiry_but_not_at_exact_expiry(self):
        expiry = self.now + timedelta(minutes=5)
        self.assertTrue(private_lockout_active(expiry - timedelta(microseconds=1), expiry))
        self.assertFalse(private_lockout_active(expiry, expiry))

    def test_no_lock_when_lock_timestamp_is_absent(self):
        self.assertFalse(private_lockout_active(self.now, None))

    def test_malformed_lock_timestamp_fails_closed(self):
        self.assertTrue(private_lockout_active(self.now, "not-a-time"))

    def test_invalid_failure_state_is_rejected(self):
        for attempts, threshold, seconds, now in (
            (True, 5, 300, self.now),
            (-1, 5, 300, self.now),
            (0, 0, 300, self.now),
            (0, 5, 0, self.now),
            (0, 5, 300, None),
        ):
            with self.subTest(attempts=attempts, threshold=threshold, seconds=seconds):
                with self.assertRaises(ValueError):
                    record_private_pin_failure(attempts, now, threshold, seconds)

from modules.legacy_private_session import valid_private_recovery_code


class LegacyRecoveryCodeValidationTests(unittest.TestCase):
    def test_accepts_bounded_printable_recovery_code(self):
        self.assertTrue(valid_private_recovery_code("Abc123-_token"))

    def test_rejects_malformed_recovery_code(self):
        for value in (None, 123, True, "", "has space", "line\\nbreak", "x" * 257):
            with self.subTest(value=value):
                self.assertFalse(valid_private_recovery_code(value))


if __name__ == '__main__':
    unittest.main()
