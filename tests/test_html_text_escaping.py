"""Regression checks for text interpolated into HTML-rendered components."""
import unittest
from pathlib import Path


SOURCE = (Path(__file__).resolve().parents[1] / "app.py").read_text(
    encoding="utf-8"
)


class HtmlTextEscapingTests(unittest.TestCase):
    def test_html_escape_is_imported(self):
        self.assertIn("import html", SOURCE)

    def test_dynamic_brain_and_circuit_text_is_escaped(self):
        self.assertIn(
            "{html.escape(translate_text(str(selected_region), language))}",
            SOURCE,
        )
        self.assertIn(
            "{html.escape(translate_text(str(data['location']), language))}",
            SOURCE,
        )
        self.assertIn(
            "{html.escape(translate_text(str(node), language))}",
            SOURCE,
        )
        self.assertIn(
            "{html.escape(translate_text(str(explanation), language))}",
            SOURCE,
        )

    def test_dynamic_experiment_and_reflection_text_is_escaped(self):
        self.assertIn("{html.escape(str(letter))}", SOURCE)
        self.assertIn(
            "{html.escape(str(st.session_state.stroop_word))}", SOURCE
        )
        self.assertIn("{html.escape(str(translate_text(prompt, language)))}", SOURCE)

    def test_speech_text_is_safe_inside_embedded_script(self):
        self.assertIn(r'.replace("<", "\\u003c")', SOURCE)
        self.assertIn(r'.replace("&", "\\u0026")', SOURCE)
        self.assertIn(r'.replace(">", "\\u003e")', SOURCE)
        self.assertIn(r'.replace("\u2028", "\\u2028")', SOURCE)
        self.assertIn(r'.replace("\u2029", "\\u2029")', SOURCE)

    def test_speech_button_label_is_escaped(self):
        self.assertIn("{html.escape(str(label))}", SOURCE)

    def test_dynamic_brand_text_is_escaped_in_html(self):
        self.assertIn("{html.escape(str(APP_NAME))}", SOURCE)
        self.assertIn(
            "{html.escape(translate_text(TAGLINE, language))}", SOURCE
        )
        self.assertIn("{html.escape(str(app_name))}", SOURCE)
        self.assertIn("{html.escape(str(creator))}", SOURCE)


if __name__ == "__main__":
    unittest.main()
