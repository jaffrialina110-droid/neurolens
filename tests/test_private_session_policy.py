"""Executable tests for the legacy private-vault session expiry policy."""

import math
import unittest

from modules.legacy_private_session import (
    private_session_expired,
    private_timeout_seconds,
)


class PrivateSessionPolicyTests(unittest.TestCase):
    def test_session_remains_active_immediately_before_timeout(self):
        self.assertFalse(private_session_expired(599.999, 600))

    def test_session_expires_at_exact_timeout_boundary(self):
        self.assertTrue(private_session_expired(600, 600))

    def test_session_expires_after_timeout(self):
        self.assertTrue(private_session_expired(600.001, 600))

    def test_invalid_elapsed_or_timeout_values_fail_closed(self):
        invalid_cases = (
            (-1, 600),
            (0, 0),
            (1, -1),
            (True, 600),
            (600, False),
            ("600", 600),
            (600, "600"),
            (math.nan, 600),
            (math.inf, 600),
            (600, math.inf),
        )
        for elapsed, timeout in invalid_cases:
            with self.subTest(elapsed=elapsed, timeout=timeout):
                self.assertTrue(private_session_expired(elapsed, timeout))

    def test_ten_minute_timeout_converts_to_six_hundred_seconds(self):
        self.assertEqual(private_timeout_seconds(10), 600)

    def test_fractional_positive_timeout_is_supported(self):
        self.assertEqual(private_timeout_seconds(0.5), 30)

    def test_invalid_timeout_configuration_is_rejected(self):
        invalid_values = (0, -1, True, False, "10", None, math.nan, math.inf)
        for value in invalid_values:
            with self.subTest(value=value):
                self.assertIsNone(private_timeout_seconds(value))


if __name__ == "__main__":
    unittest.main()
