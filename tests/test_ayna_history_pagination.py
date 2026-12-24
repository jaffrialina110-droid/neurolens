"""Static regression checks for bounded Ayna history pagination."""

import ast
import unittest
from pathlib import Path


class AynaHistoryPaginationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        source = (Path(__file__).resolve().parents[1] / "app.py").read_text(
            encoding="utf-8"
        )
        cls.tree = ast.parse(source)
        cls.source = source

    def test_page_size_is_capped_at_fifty(self):
        assignment = next(
            node for node in self.tree.body
            if isinstance(node, ast.Assign)
            and any(
                isinstance(target, ast.Name)
                and target.id == "AYNA_HISTORY_PAGE_SIZE"
                for target in node.targets
            )
        )
        self.assertEqual(ast.literal_eval(assignment.value), 50)

    def test_message_query_uses_parameterized_limit_and_offset(self):
        loader = next(
            node for node in self.tree.body
            if isinstance(node, ast.FunctionDef)
            and node.name == "ayna_load_messages"
        )
        source = ast.get_source_segment(self.source, loader)
        self.assertIn("LIMIT ? OFFSET ?", source)
        self.assertIn("safe_limit", source)
        self.assertIn("safe_offset", source)
        self.assertIn("list(reversed(rows))", source)

    def test_message_query_has_matching_conversation_order_index(self):
        schema = self.source[
            self.source.index("CREATE TABLE IF NOT EXISTS ai_messages"):
            self.source.index("CREATE TABLE IF NOT EXISTS challenge_results")
        ]
        self.assertIn(
            "idx_ai_messages_conversation_created_id", schema
        )
        self.assertIn(
            "ON ai_messages(conversation_id, created_at DESC, id DESC)",
            schema,
        )
        loader = next(
            node for node in self.tree.body
            if isinstance(node, ast.FunctionDef)
            and node.name == "ayna_load_messages"
        )
        source = ast.get_source_segment(self.source, loader)
        self.assertIn("ORDER BY m.created_at DESC, m.id DESC", source)

    def test_message_count_is_conversation_owner_scoped(self):
        counter = next(
            node for node in self.tree.body
            if isinstance(node, ast.FunctionDef)
            and node.name == "ayna_count_messages"
        )
        source = ast.get_source_segment(self.source, counter)
        self.assertIn("ayna_user_owns_conversation", source)
        self.assertIn("c.user_id = ?", source)

    def test_ui_provides_older_and_newer_navigation(self):
        page = next(
            node for node in self.tree.body
            if isinstance(node, ast.FunctionDef)
            and node.name == "page_ayna_ai"
        )
        source = ast.get_source_segment(self.source, page)
        self.assertIn('"← Older"', source)
        self.assertIn('"Newer →"', source)
        self.assertIn("AYNA_HISTORY_PAGE_SIZE", source)


if __name__ == "__main__":
    unittest.main()
