"""Regression checks for user-controlled appointment request display."""
import unittest
from pathlib import Path


SOURCE = (Path(__file__).resolve().parents[1] / "app.py").read_text(
    encoding="utf-8"
)


class AppointmentRequestRenderingTests(unittest.TestCase):
    def test_expander_label_is_static(self):
        self.assertIn('with st.expander(f"{translate_text(\'Appointment request\', language)} {index}"):', SOURCE)
        self.assertNotIn(
            'with st.expander(\n            f"{request.get(\'purpose\'', SOURCE
        )

    def test_user_provided_purpose_is_rendered_as_text(self):
        self.assertIn(
            'st.write(f"**{translate_text(\'Purpose:\', language)}**", translate_text(request.get("purpose", "Appointment"), language))',
            SOURCE,
        )

    def test_unknown_historical_states_are_displayed_as_not_recorded(self):
        self.assertIn('request.get("payment_status") or "Not recorded"', SOURCE)
        self.assertIn('request.get("appointment_status") or "Not recorded"', SOURCE)
    def test_request_details_remain_visible(self):
        self.assertIn('st.write(f"**{translate_text(\'Preferred date:\', language)}**", request.get("preferred_date"))', SOURCE)
        self.assertIn('st.write(f"**{translate_text(\'Preferred time:\', language)}**", request.get("preferred_time"))', SOURCE)
        self.assertIn('st.write(f"**{translate_text(\'Request:\', language)}**", request.get("message"))', SOURCE)


if __name__ == "__main__":
    unittest.main()
