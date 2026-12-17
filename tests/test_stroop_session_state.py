"""Regression checks for safe Stroop session-state handling."""
import unittest
from pathlib import Path


SOURCE = (Path(__file__).resolve().parents[1] / "app.py").read_text(
    encoding="utf-8"
)


class StroopSessionStateTests(unittest.TestCase):
    def test_stroop_state_is_validated_as_one_allowed_color_pair(self):
        start = SOURCE.index("def stroop_experiment():")
        end = SOURCE.find("\ndef ", start + 1)
        body = SOURCE[start:end if end != -1 else None]

        combined_guard = (
            "if (\n"
            "        st.session_state.stroop_word not in colors\n"
            "        or st.session_state.stroop_ink not in colors\n"
            "    ):"
        )
        color_lookup = "color:{colors[st.session_state.stroop_ink]}"

        self.assertIn(combined_guard, body)
        self.assertLess(body.index(combined_guard), body.index(color_lookup))
        self.assertIn(
            "st.session_state.stroop_word = None", body[body.index(combined_guard):]
        )
        self.assertIn(
            "st.session_state.stroop_ink = None", body[body.index(combined_guard):]
        )


if __name__ == "__main__":
    unittest.main()
