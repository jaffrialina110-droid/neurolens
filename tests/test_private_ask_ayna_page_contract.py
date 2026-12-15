"""Source-contract checks for the Private Ask Ayna app integration."""

import ast
from pathlib import Path
import unittest
from types import SimpleNamespace


APP_SOURCE = Path(__file__).resolve().parents[1] / "app.py"
SOURCE = APP_SOURCE.read_text(encoding="utf-8")
TREE = ast.parse(SOURCE)


def function_node(name):
    for node in TREE.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == name:
            return node
    raise AssertionError("Missing function: " + name)


def called_names(node):
    return {
        child.func.id
        for child in ast.walk(node)
        if isinstance(child, ast.Call) and isinstance(child.func, ast.Name)
    }


class PrivateAskAynaPageContractTests(unittest.TestCase):
    def test_page_requires_login_vault_key_and_separate_store(self):
        node = function_node("page_private_ask_ayna")
        calls = called_names(node)
        self.assertIn("require_login", calls)
        self.assertIn("private_session_master_key", calls)
        self.assertIn("SqlitePrivateAskAynaStore", calls)
        self.assertIn("encrypt_private_data", {
            child.id for child in ast.walk(node) if isinstance(child, ast.Name)
        })
        self.assertNotIn("ayna_save_message", calls)
        self.assertNotIn("ayna_load_messages", calls)

    def test_private_ai_prompt_does_not_attach_normal_research_context(self):
        node = function_node("private_ask_ayna_generate_response")
        calls = called_names(node)
        self.assertIn("ayna_system_prompt", calls)
        self.assertNotIn("ayna_generate_response", calls)
        identifiers = {
            child.id for child in ast.walk(node) if isinstance(child, ast.Name)
        }
        self.assertNotIn("research_summary_text", identifiers)

    def test_gemini_provider_failure_does_not_consume_ai_request_quota(self):
        node = function_node("private_ask_ayna_generate_response")
        namespace = {
            "genai": SimpleNamespace(
                Client=lambda **_kwargs: SimpleNamespace(
                    models=SimpleNamespace(
                        generate_content=lambda **_kwargs: (_ for _ in ()).throw(
                            RuntimeError("synthetic provider outage")
                        )
                    )
                )
            ),
            "GEMINI_API_KEY": "test-key",
            "GEMINI_MODEL": "test-model",
            "AI_SESSION_LIMIT": 20,
            "st": SimpleNamespace(
                session_state=SimpleNamespace(
                    ai_requests=3,
                    get=lambda key, default=0: 3 if key == "ai_requests" else default,
                )
            ),
            "ayna_system_prompt": lambda _language: "Safe test prompt",
        }
        isolated = ast.Module(body=[node], type_ignores=[])
        exec(compile(isolated, "<private-ask-ayna-test>", "exec"), namespace)

        answer = namespace["private_ask_ayna_generate_response"](
            "A private question", [], "English"
        )

        self.assertIsNone(answer)
        self.assertEqual(namespace["st"].session_state.ai_requests, 3)

    def test_empty_gemini_response_does_not_consume_ai_request_quota(self):
        node = function_node("private_ask_ayna_generate_response")
        namespace = {
            "genai": SimpleNamespace(
                Client=lambda **_kwargs: SimpleNamespace(
                    models=SimpleNamespace(
                        generate_content=lambda **_kwargs: SimpleNamespace(text="  ")
                    )
                )
            ),
            "GEMINI_API_KEY": "test-key",
            "GEMINI_MODEL": "test-model",
            "AI_SESSION_LIMIT": 20,
            "st": SimpleNamespace(
                session_state=SimpleNamespace(
                    ai_requests=4,
                    get=lambda key, default=0: 4 if key == "ai_requests" else default,
                )
            ),
            "ayna_system_prompt": lambda _language: "Safe test prompt",
        }
        isolated = ast.Module(body=[node], type_ignores=[])
        exec(compile(isolated, "<private-ask-ayna-test>", "exec"), namespace)

        answer = namespace["private_ask_ayna_generate_response"](
            "A private question", [], "English"
        )

        self.assertIsNone(answer)
        self.assertEqual(namespace["st"].session_state.ai_requests, 4)

    def test_ai_request_quota_is_consumed_only_after_encrypted_reply_is_saved(self):
        generator_source = ast.get_source_segment(
            SOURCE, function_node("private_ask_ayna_generate_response")
        )
        self.assertNotIn("st.session_state.ai_requests =", generator_source)

        helper_names = (
            "private_ask_ayna_cache_pending_reply",
            "private_ask_ayna_get_pending_reply",
            "private_ask_ayna_clear_pending_reply",
            "private_ask_ayna_save_reply",
        )
        helpers = [function_node(name) for name in helper_names]

        class FakeSessionState(dict):
            ai_requests = 5

        state = FakeSessionState()
        state["ai_requests"] = 5
        state.ai_requests = 5
        namespace = {"st": SimpleNamespace(session_state=state)}
        isolated = ast.Module(body=helpers, type_ignores=[])
        exec(compile(isolated, "<private-ask-yna-save-test>", "exec"), namespace)

        class FakeStore:
            def __init__(self, succeeds):
                self.succeeds = succeeds
                self.calls = []

            def append_message(self, conversation_id, role, answer):
                self.calls.append((conversation_id, role, answer))
                return self.succeeds

        cache = namespace["private_ask_ayna_cache_pending_reply"]
        get_cached = namespace["private_ask_ayna_get_pending_reply"]
        save_reply = namespace["private_ask_ayna_save_reply"]

        failed_store = FakeStore(False)
        self.assertTrue(cache("user-1", "a" * 32, "Ayna's answer"))
        self.assertEqual(get_cached("user-1", "a" * 32), "Ayna's answer")
        self.assertIsNone(get_cached("user-2", "a" * 32))
        self.assertFalse(save_reply(failed_store, "a" * 32, "Ayna's answer", "user-1"))
        self.assertEqual(namespace["st"].session_state.ai_requests, 5)
        self.assertEqual(len(failed_store.calls), 1)
        self.assertEqual(get_cached("user-1", "a" * 32), "Ayna's answer")

        successful_store = FakeStore(True)
        self.assertTrue(cache("user-1", "b" * 32, "Ayna's answer"))
        self.assertTrue(save_reply(successful_store, "b" * 32, "Ayna's answer", "user-1"))
        self.assertEqual(namespace["st"].session_state.ai_requests, 6)
        self.assertEqual(len(successful_store.calls), 1)
        self.assertIsNone(get_cached("user-1", "b" * 32))

        page_source = ast.get_source_segment(
            SOURCE, function_node("page_private_ask_ayna")
        )
        self.assertEqual(page_source.count("private_ask_ayna_save_reply(store, current_id, answer, user_id)"), 1)
        self.assertEqual(page_source.count("private_ask_ayna_save_reply(store, current_id, answer)"), 1)
        self.assertEqual(page_source.count("private_ask_ayna_get_pending_reply(user_id, current_id)"), 1)
        self.assertEqual(page_source.count("private_ask_ayna_cache_pending_reply("), 2)

    def test_gemini_consent_is_cleared_when_vault_locks_or_account_changes(self):
        for function_name in (
            "clear_private_session",
            "clear_account_scoped_session_data",
        ):
            node = function_node(function_name)
            source = ast.get_source_segment(SOURCE, node)
            self.assertIn('"private_ask_ayna_gemini_consent"', source)
            self.assertIn('"private_ask_ayna_pending_reply"', source)
            self.assertIn("st.session_state.pop", source)

    def test_private_page_is_exposed_and_feature_audit_updated(self):
        self.assertIn('"Private Ask Ayna"', SOURCE)
        self.assertIn('"page_private_ask_ayna"', SOURCE)
        self.assertIn("Staging UI and encrypted storage integrated", SOURCE)

    def test_page_discloses_gemini_provider_transfer(self):
        node = function_node("page_private_ask_ayna")
        literals = [
            child.value for child in ast.walk(node)
            if isinstance(child, ast.Constant) and isinstance(child.value, str)
        ]
        combined = " ".join(literals).lower()
        self.assertIn("sent to the configured gemini service", combined)

    def test_gemini_transfer_requires_explicit_opt_in(self):
        node = function_node("page_private_ask_ayna")
        checkbox_calls = [
            child for child in ast.walk(node)
            if isinstance(child, ast.Call)
            and isinstance(child.func, ast.Attribute)
            and child.func.attr == "checkbox"
        ]
        self.assertTrue(checkbox_calls)
        consent_call = checkbox_calls[0]
        keywords = {item.arg: item.value for item in consent_call.keywords}
        self.assertIsInstance(keywords.get("value"), ast.Constant)
        self.assertIs(keywords["value"].value, False)
        self.assertIn("private_ask_ayna_gemini_consent",
                      ast.get_source_segment(SOURCE, consent_call))
        page_source = ast.get_source_segment(SOURCE, node)
        guard_position = page_source.index("if not gemini_consent:")
        save_position = page_source.index('store.append_message(current_id, "user", prompt)')
        send_position = page_source.index("private_ask_ayna_generate_response(prompt")
        self.assertLess(guard_position, save_position)
        self.assertLess(guard_position, send_position)
        self.assertIn("Your message was not saved or sent", page_source)


if __name__ == "__main__":
    unittest.main()
