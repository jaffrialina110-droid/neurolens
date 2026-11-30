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


if __name__ == '__main__':
    unittest.main()
