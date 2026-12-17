"""Contract tests for the Personal Healing private-vault access gate."""
import ast
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SOURCE = (ROOT / "app.py").read_text(encoding="utf-8")
TREE = ast.parse(SOURCE, filename="app.py")


def source_for(name):
    for node in TREE.body:
        if isinstance(node, ast.FunctionDef) and node.name == name:
            return ast.get_source_segment(SOURCE, node)
    raise AssertionError(f"Missing function: {name}")


class PersonalHealingPrivacyGateTests(unittest.TestCase):
    def test_personal_healing_requires_authenticated_account(self):
        source = source_for("page_personal_healing")
        self.assertIn("if not require_login():", source)
        self.assertIn("return", source)

    def test_personal_healing_requires_active_private_vault_session(self):
        source = source_for("page_personal_healing")
        self.assertIn("if not private_session_active():", source)
        self.assertIn('st.session_state.page = "Private Journal"', source)
        self.assertIn("st.rerun()", source)

    def test_private_lock_discards_transient_healing_content(self):
        source = source_for("clear_private_session")
        for key in (
            "healing_checkins",
            "healing_reflections",
            "healing_prompt_answer",
            "latest_self_reflection",
        ):
            with self.subTest(key=key):
                self.assertIn(f'"{key}"', source)
        self.assertIn("st.session_state.pop(key, None)", source)
        for key in (
            "journal_entries",
            "ebook_chapters",
            "private_ask_ayna_messages",
            "private_ask_ayna_conversation_id",
            "private_ask_ayna_input",
        ):
            with self.subTest(key=key):
                self.assertIn(f'"{key}"', source)

    def test_user_can_manually_lock_personal_healing(self):
        source = source_for("page_personal_healing")
        self.assertIn('translate_text("Lock Personal Healing", language)', source)
        self.assertIn("if st.button(", source)
        self.assertIn("clear_private_session()", source)
        self.assertIn("st.rerun()", source)

    def test_reflection_inputs_appear_only_after_private_access_gate(self):
        source = source_for("page_personal_healing")
        gate_end = source.index('st.session_state.page = "Private Journal"')
        return_after_gate = source.index("        return", gate_end)
        reflection_input = source.index('st.text_area(')
        checkin_input = source.index('st.select_slider(')
        self.assertGreater(reflection_input, return_after_gate)
        self.assertGreater(checkin_input, return_after_gate)

    def test_roman_english_slider_defaults_match_translated_options(self):
        source = source_for("page_personal_healing")
        self.assertIn('value=translate_text("Neutral", language)', source)
        self.assertIn('value=translate_text("Moderate", language)', source)

    def test_healing_record_type_is_checked_before_set_membership(self):
        source = source_for("save_private_healing_record")
        self.assertIn('type(record_type) is not str', source)
        self.assertIn('record_type not in {"checkin", "reflection"}', source)
    def test_healing_records_are_encrypted_before_database_insert(self):
        source = source_for("save_private_healing_record")
        self.assertIn("private_session_master_key()", source)
        self.assertIn("encrypt_private_data(payload, master_key)", source)
        self.assertIn("INSERT INTO personal_healing_entries", source)
        self.assertIn("st.session_state.user_id", source)

    def test_healing_records_are_selected_by_authenticated_user(self):
        source = source_for("get_private_healing_records")
        self.assertIn("private_session_master_key()", source)
        self.assertIn("decrypt_private_data(encrypted, master_key)", source)
        self.assertIn("WHERE user_id = ?", source)
        self.assertIn("st.session_state.user_id", source)
        self.assertIn("LIMIT 100", source)

    def test_personal_healing_does_not_copy_private_journal_into_owner_dashboard(self):
        owner_source = source_for("page_owner_control_center")
        normalized = " ".join(owner_source.lower().split())
        self.assertNotIn("journal_entries", normalized)
        self.assertNotIn("healing_reflections", normalized)
        self.assertNotIn("healing_checkins", normalized)


if __name__ == "__main__":
    unittest.main()
