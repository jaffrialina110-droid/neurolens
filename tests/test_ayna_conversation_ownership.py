"""Regression tests for per-account Ayna conversation ownership."""

import ast
import unittest
from pathlib import Path


class AynaConversationOwnershipTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tree = ast.parse(
            (Path(__file__).resolve().parents[1] / "app.py").read_text(
                encoding="utf-8"
            )
        )
        cls.functions = {
            node.name: node for node in tree.body
            if isinstance(node, ast.FunctionDef)
        }

    def test_message_helpers_require_owner_scoped_conversation(self):
        for name in ("ayna_save_message", "ayna_load_messages"):
            function = self.functions[name]
            args = [arg.arg for arg in function.args.args]
            self.assertEqual(args[:2], ["user_id", "conversation_id"])
            source = ast.get_source_segment(
                (Path(__file__).resolve().parents[1] / "app.py").read_text(
                    encoding="utf-8"
                ),
                function,
            )
            self.assertIn("ayna_user_owns_conversation", source)
            self.assertIn("user_id", source)

    def test_conversation_ownership_query_binds_user_and_conversation(self):
        function = self.functions["ayna_user_owns_conversation"]
        source = ast.get_source_segment(
            (Path(__file__).resolve().parents[1] / "app.py").read_text(
                encoding="utf-8"
            ),
            function,
        )
        self.assertIn("WHERE id = ? AND user_id = ?", source)


    def test_saved_messages_store_verified_conversation_owner(self):
        function = self.functions["ayna_save_message"]
        source = ast.get_source_segment(
            (Path(__file__).resolve().parents[1] / "app.py").read_text(
                encoding="utf-8"
            ),
            function,
        )
        self.assertIn(
            "(id, conversation_id, user_id, role, content, created_at)",
            source,
        )
        self.assertIn("message_id = secrets.token_hex(16)", source)
        self.assertIn("SELECT ?, id, user_id, ?, ?, ?", source)

    def test_chat_page_passes_authenticated_user_id_to_message_helpers(self):
        function = self.functions["page_ayna_ai"]
        calls = [
            node for node in ast.walk(function)
            if isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id in ("ayna_save_message", "ayna_load_messages")
        ]
        self.assertGreaterEqual(len(calls), 3)
        for call in calls:
            self.assertIsInstance(call.args[0], ast.Name)
            self.assertEqual(call.args[0].id, "user_id")


    def test_chat_page_revalidates_session_conversation_ownership(self):
        function = self.functions["page_ayna_ai"]
        calls = [
            node for node in ast.walk(function)
            if isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id == "ayna_user_owns_conversation"
        ]
        self.assertTrue(calls)
        self.assertEqual(len(calls[0].args), 2)
        self.assertEqual(calls[0].args[0].id, "user_id")
        self.assertEqual(calls[0].args[1].id, "conversation_id")

    def test_message_save_returns_database_write_result(self):
        function = self.functions["ayna_save_message"]
        source = ast.get_source_segment(
            (Path(__file__).resolve().parents[1] / "app.py").read_text(
                encoding="utf-8"
            ),
            function,
        )
        self.assertIn("saved = db_execute(", source)
        self.assertIn("return bool(saved)", source)


    def test_message_persistence_enforces_role_specific_size_limits(self):
        function = self.functions["ayna_save_message"]
        source = ast.get_source_segment(
            (Path(__file__).resolve().parents[1] / "app.py").read_text(
                encoding="utf-8"
            ),
            function,
        )
        self.assertIn('content_limit = 4000 if role == "user" else 12000', source)
        self.assertIn("len(content) > content_limit", source)
        page_source = ast.get_source_segment(
            (Path(__file__).resolve().parents[1] / "app.py").read_text(
                encoding="utf-8"
            ),
            self.functions["page_ayna_ai"],
        )
        self.assertIn("max_chars=4000", page_source)

    def test_conversation_creation_uses_generated_exact_id(self):
        function = self.functions["ayna_create_conversation"]
        source = ast.get_source_segment(
            (Path(__file__).resolve().parents[1] / "app.py").read_text(
                encoding="utf-8"
            ),
            function,
        )
        self.assertIn("conversation_id = secrets.token_hex(16)", source)
        self.assertIn("(id, user_id, title, created_at, updated_at)", source)
        self.assertIn("return conversation_id if created else None", source)
        self.assertNotIn("ORDER BY created_at DESC", source)


    def test_chat_page_discloses_plaintext_storage_and_avoids_private_claim(self):
        page_source = ast.get_source_segment(
            (Path(__file__).resolve().parents[1] / "app.py").read_text(
                encoding="utf-8"
            ),
            self.functions["page_ayna_ai"],
        )
        self.assertIn("not encrypted at rest", page_source)
        self.assertIn("account chat history", page_source)
        self.assertNotIn("saved privately", page_source)
        self.assertNotIn("private conversation history", page_source)


    def test_voice_chat_save_message_uses_account_history_wording(self):
        page_source = ast.get_source_segment(
            (Path(__file__).resolve().parents[1] / "app.py").read_text(
                encoding="utf-8"
            ),
            self.functions["page_ayna_ai"],
        )
        self.assertIn(
            "Voice question and Ayna's answer saved \"\n"
            "                                    \"to your account chat history.\"",
            page_source,
        )
        self.assertNotIn("to your private chat history.", page_source)



    def test_account_cleanup_removes_ayna_voice_and_history_widget_state(self):
        function = next(
            node for node in ast.walk(ast.parse(
                (Path(__file__).resolve().parents[1] / "app.py").read_text(
                    encoding="utf-8"
                )
            ))
            if isinstance(node, ast.FunctionDef)
            and node.name == "clear_account_scoped_session_data"
        )
        keys = set()
        for node in ast.walk(function):
            if isinstance(node, ast.For) and isinstance(node.iter, ast.Tuple):
                keys.update(
                    element.value
                    for element in node.iter.elts
                    if isinstance(element, ast.Constant)
                    and isinstance(element.value, str)
                )
        self.assertTrue({
            "ayna_conversation_id",
            "ayna_chat_messages",
            "ayna_history_page",
            "ayna_history_page_conversation",
            "ayna_voice_question",
        }.issubset(keys))



if __name__ == "__main__":
    unittest.main()
