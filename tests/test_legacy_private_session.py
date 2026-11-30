import unittest

from modules.legacy_private_session import private_session_expired


class LegacyPrivateSessionExpiryTests(unittest.TestCase):
    def test_remains_active_just_before_ten_minute_boundary(self):
        self.assertFalse(private_session_expired(599.999, 600))

    def test_expires_at_exact_ten_minute_boundary(self):
        self.assertTrue(private_session_expired(600, 600))

    def test_expires_after_ten_minute_boundary(self):
        self.assertTrue(private_session_expired(600.001, 600))

    def test_clock_rollback_fails_closed(self):
        self.assertTrue(private_session_expired(-0.001, 600))

    def test_invalid_values_fail_closed(self):
        for elapsed, timeout in ((True, 600), (1, False), (float('nan'), 600), (1, 0), (1, -1), ('1', 600)):
            with self.subTest(elapsed=elapsed, timeout=timeout):
                self.assertTrue(private_session_expired(elapsed, timeout))


if __name__ == '__main__':
    unittest.main()
