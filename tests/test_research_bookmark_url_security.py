"""Tests for safe external research bookmark URLs."""
import ast
import unittest
from pathlib import Path
from urllib.parse import urlsplit


ROOT = Path(__file__).resolve().parents[1]
SOURCE = (ROOT / "app.py").read_text(encoding="utf-8")
TREE = ast.parse(SOURCE)


def load_functions(namespace):
    names = {"safe_external_http_url", "save_research_bookmark"}
    nodes = [
        node for node in TREE.body
        if isinstance(node, ast.FunctionDef) and node.name in names
    ]
    if {node.name for node in nodes} != names:
        raise AssertionError("Bookmark security functions not found")
    module = ast.Module(body=nodes, type_ignores=[])
    ast.fix_missing_locations(module)
    exec(compile(module, "app.py", "exec"), namespace)


class SafeExternalBookmarkUrlTests(unittest.TestCase):
    def setUp(self):
        self.writes = []
        self.namespace = {
            "st": type("Streamlit", (), {
                "session_state": type("SessionState", (), {"user_id": "test-user"})()
            })(),
            "urlsplit": urlsplit,
            "require_login": lambda: True,
            "db_execute": lambda query, values=(): (
                self.writes.append((query, values)) or True
            ),
            "secrets": type("Secrets", (), {"token_hex": staticmethod(lambda n: "a" * 32)}),
            "datetime": type("DateTime", (), {
                "now": staticmethod(lambda: type("Now", (), {
                    "isoformat": staticmethod(lambda: "2026-12-04T00:00:00")
                })())
            }),
        }
        load_functions(self.namespace)

    def test_accepts_absolute_http_and_https_urls(self):
        validate = self.namespace["safe_external_http_url"]
        for value in (
            "https://example.org/article",
            "http://example.org:8080/path?q=brain",
        ):
            with self.subTest(value=value):
                self.assertEqual(validate(value), value)

    def test_rejects_non_http_schemes_and_relative_urls(self):
        validate = self.namespace["safe_external_http_url"]
        for value in (
            "javascript:alert(1)",
            "data:text/html,hello",
            "file:///etc/passwd",
            "//example.org/article",
            "/relative/path",
        ):
            with self.subTest(value=value):
                self.assertIsNone(validate(value))

    def test_rejects_missing_host_credentials_and_malformed_ports(self):
        validate = self.namespace["safe_external_http_url"]
        for value in (
            "https:///missing-host",
            "https://user:pass@example.org/",
            "https://example.org:bad/",
            "https://example.org:70000/",
        ):
            with self.subTest(value=value):
                self.assertIsNone(validate(value))

    def test_rejects_control_characters_and_oversized_urls(self):
        validate = self.namespace["safe_external_http_url"]
        self.assertIsNone(validate("https://example.org/a\nheader"))
        self.assertIsNone(validate("https://example.org/" + "x" * 2048))
        self.assertIsNone(validate(None))

    def test_research_library_uses_validated_link_button(self):
        page = next(
            node for node in TREE.body
            if isinstance(node, ast.FunctionDef)
            and node.name == "page_research_library"
        )
        page_source = ast.get_source_segment(SOURCE, page)
        self.assertIn("safe_external_http_url(article_url)", page_source)
        self.assertIn("st.link_button(", page_source)
        self.assertIn('f"Publication {index + 1}"', page_source)
        self.assertIn("st.write(title)", page_source)
        self.assertNotIn('f"{index + 1}. {title}"', page_source)
        self.assertNotIn('f"[Open publication]({article_url})"', page_source)

    def test_bookmark_save_rejects_unsafe_url_before_database_write(self):
        save = self.namespace["save_research_bookmark"]
        for value in ("javascript:alert(1)", "https://user:pass@example.org/"):
            with self.subTest(value=value):
                self.assertFalse(save("Research title", value))
        self.assertEqual(self.writes, [])

    def test_bookmark_save_accepts_safe_url_and_bounded_title(self):
        save = self.namespace["save_research_bookmark"]
        self.assertTrue(save("Research title", "https://example.org/paper"))
        self.assertEqual(len(self.writes), 1)
        self.assertIn("https://example.org/paper", self.writes[0][1])
        self.assertFalse(save("x" * 301, "https://example.org/paper"))
        self.assertEqual(len(self.writes), 1)


if __name__ == "__main__":
    unittest.main()
