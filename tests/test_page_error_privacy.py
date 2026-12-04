"""Ensure page exceptions never expose raw internal error text."""
import ast
import unittest
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace


ROOT = Path(__file__).resolve().parents[1]
APP_SOURCE = (ROOT / "app.py").read_text(encoding="utf-8")


def extract_page_dispatch():
    tree = ast.parse(APP_SOURCE, filename="app.py")
    node = next(
        item for item in tree.body
        if isinstance(item, ast.FunctionDef)
        and item.name == "neurolens_render_current_page"
    )
    module = ast.Module(body=[node], type_ignores=[])
    ast.fix_missing_locations(module)
    return compile(module, "app.py", "exec")


class SessionState(dict):
    """Match Streamlit's dictionary and attribute-style session access."""

    def __getattr__(self, name):
        try:
            return self[name]
        except KeyError as error:
            raise AttributeError(name) from error

    def __setattr__(self, name, value):
        self[name] = value


class FakeStreamlit:
    def __init__(self):
        self.session_state = SessionState(
            page="Private Page",
            health_log=[],
        )
        self.messages = []

    def error(self, value):
        self.messages.append(("error", value))

    def caption(self, value):
        self.messages.append(("caption", value))

    def warning(self, value):
        self.messages.append(("warning", value))

    def info(self, value):
        self.messages.append(("info", value))


class PageErrorPrivacyTests(unittest.TestCase):
    def test_raw_exception_is_not_shown_or_saved(self):
        secret = "sqlite:///private/server/path.db SELECT password_hash"
        streamlit = FakeStreamlit()

        def fail_page():
            raise RuntimeError(secret)

        namespace = {
            "st": streamlit,
            "require_login": lambda: True,
            "neurolens_find_page_function": lambda _name: fail_page,
            "datetime": datetime,
        }
        exec(extract_page_dispatch(), namespace)
        namespace["neurolens_render_current_page"]()

        visible = repr(streamlit.messages)
        saved = repr(streamlit.session_state)
        self.assertNotIn(secret, visible)
        self.assertNotIn(secret, saved)
        self.assertEqual(
            streamlit.session_state["last_error"],
            "Page execution failed.",
        )
        self.assertEqual(
            streamlit.session_state["health_log"][0]["message"],
            "Page execution failed.",
        )
        self.assertNotIn(
            "Technical error details",
            visible,
        )


if __name__ == "__main__":
    unittest.main()
