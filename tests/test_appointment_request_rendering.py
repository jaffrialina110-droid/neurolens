"""Regression checks for user-controlled appointment request display."""
import unittest
from pathlib import Path


SOURCE = (Path(__file__).resolve().parents[1] / "app.py").read_text(
    encoding="utf-8"
)


class AppointmentRequestRenderingTests(unittest.TestCase):
    def test_expander_label_is_static(self):
        self.assertIn('with st.expander(f"Appointment request {index}"):', SOURCE)
        self.assertNotIn(
            'with st.expander(\n            f"{request.get(\'purpose\'', SOURCE
        )

    def test_user_provided_purpose_is_rendered_as_text(self):
        self.assertIn(
            'st.write("**Purpose:**", request.get("purpose", "Appointment"))',
            SOURCE,
        )

    def test_request_details_remain_visible(self):
        self.assertIn('st.write("**Preferred date:**", request.get("preferred_date"))', SOURCE)
        self.assertIn('st.write("**Preferred time:**", request.get("preferred_time"))', SOURCE)
        self.assertIn('st.write("**Request:**", request.get("message"))', SOURCE)


if __name__ == "__main__":
    unittest.main()
