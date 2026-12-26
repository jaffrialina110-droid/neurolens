"""Tests for account-history restoration of NeuroGames adaptive levels."""

import unittest
from types import SimpleNamespace
from unittest.mock import patch

from modules import experiments


class NeuroGamesDifficultyRestoreTests(unittest.TestCase):
    def setUp(self):
        self.session_state = {}
        self.streamlit_stub = SimpleNamespace(session_state=self.session_state)
        self.patch_streamlit = patch.object(experiments, "st", self.streamlit_stub)
        self.patch_streamlit.start()
        self.addCleanup(self.patch_streamlit.stop)

    def test_restores_latest_saved_level_for_each_game(self):
        rows = [
            {
                "challenge_type": "NeuroGames — Working Memory Challenge",
                "details": '{"next_level": 4}',
            },
            {
                "challenge_type": "NeuroGames — Working Memory Challenge",
                "details": '{"next_level": 2}',
            },
            {
                "challenge_type": "NeuroGames — Reward Prediction Challenge",
                "details": {"next_level": 3},
            },
        ]

        restored = experiments.restore_difficulty_from_history(rows)

        self.assertEqual(restored, 2)
        self.assertEqual(experiments.get_difficulty("working_memory"), 3)
        self.assertEqual(experiments.get_difficulty("reward"), 2)

    def test_resets_levels_when_account_has_no_saved_history(self):
        experiments.set_difficulty("working_memory", 4)

        restored = experiments.restore_difficulty_from_history([])

        self.assertEqual(restored, 0)
        self.assertEqual(experiments.get_difficulty("working_memory"), 0)

    def test_ignores_malformed_or_unknown_history_rows(self):
        rows = [
            {"challenge_type": "NeuroGames — Unknown Game", "details": '{"next_level": 3}'},
            {"challenge_type": "NeuroGames — Working Memory Challenge", "details": "not-json"},
            {"challenge_type": "NeuroGames — Attention Challenge", "details": {"next_level": True}},
        ]

        restored = experiments.restore_difficulty_from_history(rows)

        self.assertEqual(restored, 0)
        self.assertEqual(experiments.get_difficulty("working_memory"), 0)

    def test_account_history_restoration_starts_from_defaults(self):
        for experiment in experiments.EXPERIMENTS:
            experiments.set_difficulty(experiment["id"], 2)

        experiments.restore_difficulty_from_history([
            {
                "challenge_type": "NeuroGames — Working Memory Challenge",
                "details": {"next_level": 2},
            }
        ])

        self.assertEqual(experiments.get_difficulty("working_memory"), 1)
        self.assertEqual(experiments.get_difficulty("attention"), 0)


if __name__ == "__main__":
    unittest.main()
