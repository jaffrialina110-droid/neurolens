"""Regression tests for safe eBook chapter title rendering."""
import ast
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SOURCE = (ROOT / "app.py").read_text(encoding="utf-8")
TREE = ast.parse(SOURCE)


class EbookChapterTitleRenderingTests(unittest.TestCase):
    def test_user_title_is_rendered_as_plain_text_not_expander_label(self):
        page = next(
            node for node in TREE.body
            if isinstance(node, ast.FunctionDef)
            and node.name == "page_personal_ebook"
        )
        page_source = ast.get_source_segment(SOURCE, page)
        self.assertIn('f"Chapter {chapter.get(\'id\', \'saved\')}"', page_source)
        self.assertIn('st.write(chapter.get("title", "Untitled chapter"))', page_source)
        self.assertNotIn('chapter["title"]\n        )', page_source)


if __name__ == "__main__":
    unittest.main()
