"""Regression checks for safe rendering of staff task fields."""
import unittest
from pathlib import Path


SOURCE = (Path(__file__).resolve().parents[1] / "app.py").read_text(
    encoding="utf-8"
)


class StaffTaskRenderingTests(unittest.TestCase):
    def test_task_expander_uses_static_label(self):
        self.assertIn('with st.expander(translate_text("Staff task", language)):', SOURCE)
        self.assertNotIn(
            'f"{task.get(\'title\', \'Task\')} — {task.get(\'status\', \'Pending\')}"',
            SOURCE,
        )

    def test_user_supplied_task_fields_are_rendered_as_text(self):
        self.assertIn(
            'st.write("**Title:**", task.get("title", "Task"))', SOURCE
        )
        self.assertIn(
            'st.write("**Status:**", task.get("status", "Pending"))', SOURCE
        )
        self.assertIn(
            'st.write("**Description:**", task.get("description", ""))',
            SOURCE,
        )
        self.assertIn(
            'st.write("**Category:**", task.get("category", "General"))',
            SOURCE,
        )


if __name__ == "__main__":
    unittest.main()
