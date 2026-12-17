"""Static safety contract for the unwired NeuroSocial page adapter."""

import ast
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
PAGE_PATH = ROOT / "modules" / "neurosocial_page.py"


class NeuroSocialPageContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = PAGE_PATH.read_text(encoding="utf-8")
        cls.tree = ast.parse(cls.source, filename=str(PAGE_PATH))
        cls.functions = {
            node.name: node
            for node in cls.tree.body
            if isinstance(node, ast.FunctionDef)
        }
        cls.render_source = ast.get_source_segment(
            cls.source, cls.functions["render_neurosocial"]
        )
        cls.called_functions = {
            node.func.id
            for node in ast.walk(cls.functions["render_neurosocial"])
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
        }

    def test_page_adapter_is_separate_and_not_imported_by_app(self):
        self.assertIn("def render_neurosocial(st, connection, authenticated_context):", self.source)
        self.assertNotIn("import streamlit", self.source)
        app_source = (ROOT / "app.py").read_text(encoding="utf-8")
        self.assertNotIn("modules.neurosocial_page", app_source)

    def test_adapter_imports_without_streamlit_or_app_wiring(self):
        import importlib
        import inspect

        module = importlib.import_module("modules.neurosocial_page")
        self.assertTrue(callable(module.render_neurosocial))
        self.assertEqual(
            list(inspect.signature(module.render_neurosocial).parameters),
            ["st", "connection", "authenticated_context"],
        )

    def test_renderer_rejects_unverified_context_before_rendering(self):
        import importlib
        from modules.legacy_friend_store import FriendStoreError

        module = importlib.import_module("modules.neurosocial_page")
        with self.assertRaises(FriendStoreError):
            module.render_neurosocial(object(), object(), {"legacy_user_id": "forged"})

        from modules.authenticated_context import AuthenticatedLegacyContext

        forged = AuthenticatedLegacyContext(
            legacy_user_id="user-a", username="a", email="a@example.test",
            display_name="A", role="user",
        )
        with self.assertRaises(FriendStoreError):
            module.render_neurosocial(object(), object(), forged)

        class DerivedContext(AuthenticatedLegacyContext):
            pass

        derived = DerivedContext(
            legacy_user_id="user-a", username="a", email="a@example.test",
            display_name="A", role="user",
        )
        with self.assertRaises(FriendStoreError):
            module.render_neurosocial(object(), object(), derived)

    def test_renderer_checks_typed_context_before_any_ui_calls(self):
        guard = self.render_source.index("if not is_verified_authenticated_context(authenticated_context):")
        rejection = self.render_source.index("raise FriendStoreError", guard)
        first_ui = self.render_source.index("st.title(")
        self.assertIn("is_verified_authenticated_context(authenticated_context)", self.render_source)
        self.assertLess(guard, rejection)
        self.assertLess(rejection, first_ui)

    def test_page_calls_friend_request_and_privacy_services(self):
        required = {
            "get_request_preference",
            "set_request_preference",
            "get_discovery_preference",
            "set_discovery_preference",
            "search_friend_candidates",
            "send_friend_request",
            "list_incoming_requests",
            "list_outgoing_requests",
            "accept_friend_request",
            "decline_friend_request",
            "cancel_friend_request",
            "list_friends",
            "mute_user",
            "unmute_user",
            "list_muted_users",
            "remove_friend",
            "block_user",
            "list_blocked_users",
            "unblock_user",
            "report_user",
        }
        self.assertTrue(required.issubset(self.called_functions))

    def test_search_results_offer_mute_control(self):
        self.assertIn('neurosocial_search_mute_{member_id}', self.source)
        self.assertIn('mute_user(connection, authenticated_context, member_id)', self.source)

    def test_existing_friend_mute_and_muted_list_unmute_controls_are_visible(self):
        self.assertIn('neurosocial_mute_{friend_id}', self.source)
        self.assertIn('mute_user(connection, authenticated_context, friend_id)', self.source)
        self.assertIn('st.subheader("Muted accounts")', self.source)
        self.assertIn('neurosocial_unmute_{muted_id}', self.source)
        self.assertIn('unmute_user(connection, authenticated_context, muted_id)', self.source)
        self.assertIn('list_muted_users(connection, authenticated_context)', self.source)

    def test_page_calls_friend_minigame_services(self):
        required = {
            "create_game_challenge",
            "list_game_sessions",
            "get_game_session",
            "accept_game_challenge",
            "decline_game_challenge",
            "submit_game_answer",
        }
        self.assertTrue(required.issubset(self.called_functions))

    def test_page_does_not_expose_private_journal_or_ai_conversation_data(self):
        forbidden = (
            "journal_entries",
            "encrypted_content",
            "private_master_key",
            "ai_conversations",
            "ai_messages",
        )
        for marker in forbidden:
            self.assertNotIn(marker, self.source)

    def test_game_disclaimer_is_visible(self):
        self.assertIn("not cognitive or clinical assessment", self.source)

    def test_attention_ui_displays_target_symbol_without_exposing_answer_index(self):
        self.assertIn('session["challenge"].get("target_symbol", "◆")', self.source)
        self.assertIn('Find the target symbol: {target_symbol}', self.source)
        self.assertNotIn("symbols[target_index]", self.source)

    def test_report_confirmation_does_not_claim_moderation_review(self):
        self.assertIn('st.success("Report submitted privately.")', self.source)
        self.assertNotIn("submitted privately for review", self.source)


if __name__ == "__main__":
    unittest.main()
