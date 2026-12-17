"""Regression checks for Roman English coverage in primary app pages."""
import re
import unittest
from pathlib import Path

from modules.i18n import ROMAN_ENGLISH, translate_text


SOURCE = (Path(__file__).resolve().parents[1] / "app.py").read_text(
    encoding="utf-8"
)


class MainPageTranslationTests(unittest.TestCase):
    def test_welcome_page_uses_selected_language_for_hero_and_features(self):
        self.assertIn("def page_welcome():\n    language = ayna_active_language()", SOURCE)
        self.assertIn(
            'translate_text("Welcome to NeuroLens", language)', SOURCE
        )
        self.assertIn(
            "translate_text(item[1], language)", SOURCE
        )
        self.assertIn(
            "translate_text(step, language)", SOURCE
        )

    def test_welcome_hero_interpolates_escaped_translation_values(self):
        self.assertIn(
            "    st.markdown(" + chr(10)
            + '        f"""' + chr(10)
            + '        <div class="neuro-hero">',
            SOURCE,
        )
        self.assertIn(
            '{html.escape(translate_text("Welcome to NeuroLens", language))}',
            SOURCE,
        )

    def test_main_page_titles_use_selected_language(self):
        titles = (
            "Your NeuroLens Account",
            "Interactive Brain Explorer",
            "CSTC Circuit Learning",
            "Interactive Neuroscience Lab",
            "Cognitive Challenges",
            "Private Journal",
            "Personal Healing Journey",
            "NeuroLens Research Library",
            "Personal eBook Studio",
            "📊 My Progress",
            "📅 Appointments & Consultation",
        )
        for title in titles:
            with self.subTest(title=title):
                language_expression = (
                    "language" if title == "Your NeuroLens Account"
                    else "language" if title in ("📊 My Progress", "Personal Healing Journey") else "ayna_active_language()"
                )
                self.assertIn(
                    f'st.title(translate_text("{title}", {language_expression}))',
                    SOURCE,
                )
                self.assertIsInstance(
                    translate_text(title, "Roman English"), str
                )

    def test_account_controls_and_status_labels_use_selected_language(self):
        for label in (
            "Current password",
            "New password",
            "Confirm new password",
            "Update password",
            "Username or email",
            "Create your account",
        ):
            with self.subTest(label=label):
                self.assertIn(
                    f'translate_text("{label}", language)', SOURCE
                )

    def test_account_feedback_messages_use_selected_language(self):
        start = SOURCE.index("def page_account():")
        end = SOURCE.index("def render_neural_animation():", start)
        account_source = SOURCE[start:end]
        for source in (
            "st.success(translate_text(message, language))",
            "st.error(translate_text(message, language))",
            '"You can now login using your username or email."',
        ):
            with self.subTest(source=source):
                self.assertIn(source, account_source)

        for phrase in (
            "Account created successfully.",
            "Username must contain at least 3 characters.",
            "Password must contain at least 10 characters, uppercase, lowercase and a number.",
            "Current password is incorrect.",
            "Password updated. Please log in again.",
            "You can now login using your username or email.",
        ):
            with self.subTest(phrase=phrase):
                self.assertNotEqual(
                    translate_text(phrase, "Roman English"), phrase
                )

    def test_shared_brand_header_and_footer_translate_tagline(self):
        self.assertIn(
            "translate_text(TAGLINE, language)", SOURCE
        )
        self.assertIn(
            "translate_text(TAGLINE, ayna_active_language())", SOURCE
        )

    def test_neuroscience_learning_pages_localize_controls_and_explanations(self):
        expected_source = (
            'def page_brain_explorer():',
            'translate_text("Select a brain region", language)',
            'translate_text("Main functions", language)',
            'translate_text(data["explanation"], language)',
            'def render_cstc_pathway(pathway_name):',
            'translate_text(pathway["summary"], language)',
            'translate_text(\'Circuit direction:\', language)',
            'translate_text(description, language)',
            'def page_lab():',
            'translate_text("Select your experiment", language)',
            'def page_cognitive_challenges():',
            'format_func=lambda challenge: translate_text(challenge, language)',
        )
        for source in expected_source:
            with self.subTest(source=source):
                self.assertIn(source, SOURCE)

        translated_copy = (
            "These experiments measure task performance, such as response "
            "accuracy and completion time. They do not directly measure brain activity."
        )
        self.assertNotEqual(
            translate_text(translated_copy, "Roman English"),
            translated_copy,
        )
        cstc_summary = (
            "The direct pathway is commonly described as facilitating selected "
            "actions through reduced inhibitory output from basal ganglia output nuclei."
        )
        self.assertNotEqual(
            translate_text(cstc_summary, "Roman English"),
            cstc_summary,
        )

    def test_personal_healing_journal_research_and_progress_pages_use_language(self):
        expected = (
            'def page_personal_healing():',
            'translate_text("Personal check-in", language)',
            '"A supportive space for reflection, emotional awareness and gentle self-care.",',
            '"Ayna AI provides educational and supportive guidance.',
            'translate_text("Your encrypted reflection has been saved.", language)',
            'for item in ("Very difficult", "Difficult", "Neutral", "Okay", "Good")',
            'for item in ("Very low", "Low", "Moderate", "High", "Very high")',
            'html.escape(str(translate_text(prompt, language)))',
            '"If distress feels overwhelming, consider speaking with a trusted person',
            'format_func=lambda item: translate_text(item, language)',
            'def page_private_journal():',
            'translate_text("Create your private vault", language)',
            'translate_text("Save Private Entry", language)',
            'def page_research_library():',
            'translate_text("Search research publications", language)',
            'translate_text("Bookmark Publication", language)',
            'def page_progress_dashboard():',
            'translate_text("Challenges", language)',
            'translate_text("How was your sleep quality?", language)',
        )
        for source in expected:
            with self.subTest(source=source):
                self.assertIn(source, SOURCE)

        self.assertNotEqual(
            translate_text("Personal check-in", "Roman English"),
            "Personal check-in",
        )
        self.assertNotEqual(
            translate_text("Your encrypted reflection has been saved.", "Roman English"),
            "Your encrypted reflection has been saved.",
        )
        self.assertNotEqual(
            translate_text("Very difficult", "Roman English"),
            "Very difficult",
        )
        self.assertNotEqual(
            translate_text("Search research publications", "Roman English"),
            "Search research publications",
        )

    def test_appointment_page_uses_selected_language_for_form_and_status_copy(self):
        expected = (
            'def page_appointments():',
            'translate_text("Appointment requests with Ayna Jaffri", language)',
            'translate_text(\n                "Please log in again to access your appointment requests.",\n                ayna_active_language(),\n            )',
            'format_func=lambda item: translate_text(item, language)',
            'translate_text("Preferred date", language)',
            'translate_text("Preferred time", language)',
            'translate_text("📩 Submit Appointment Request", language)',
            'translate_text("Please choose a future date.", language)',
            'translate_text(\'Appointment request\', language)',
        )
        for source in expected:
            with self.subTest(source=source):
                self.assertIn(source, SOURCE)

        for phrase in (
            "Submit your preferred date and time. Your request will remain pending until availability is checked and confirmed.",
            "Your appointment request has been submitted. Its status is Pending, not Confirmed.",
            "Ayna Jaffri is the human creator/consultation contact. Ayna AI is a separate educational AI assistant. Submitting this form does not automatically book a meeting.",
        ):
            with self.subTest(phrase=phrase):
                self.assertNotEqual(
                    translate_text(phrase, "Roman English"), phrase
                )

    def test_ayna_ai_workspace_controls_use_selected_language(self):
        expected = (
            'def page_ayna_ai():',
            'translate_text("Please log in again to access your private AI workspace.", language)',
            'translate_text("📚 Research context attached", language)',
            'translate_text("＋ New Conversation", language)',
            'translate_text("AI requests this session", language)',
            'translate_text("Gemini API is not configured.", language)',
            'translate_text("Open Interactive Lab", language)',
            'translate_text("Explore the Brain", language)',
        )
        for source in expected:
            with self.subTest(source=source):
                self.assertIn(source, SOURCE)

        for phrase in (
            "AI responses are educational assistance, not medical diagnosis or a substitute for professional advice.",
            "Voice processing failed. Try a shorter recording or check your Gemini configuration.",
        ):
            with self.subTest(phrase=phrase):
                self.assertNotEqual(
                    translate_text(phrase, "Roman English"), phrase
                )

    def test_personal_ebook_page_uses_selected_language(self):
        expected = (
            'def page_personal_ebook():',
            'language = ayna_active_language()',
            'translate_text("Create a new chapter", language)',
            'translate_text("Save Chapter", language)',
            'translate_text("My eBook Chapters", language)',
            'format_func=lambda item: translate_text(item, language)',
            'translate_text("Prepare PDF eBook", language)',
        )
        start = SOURCE.index('def page_personal_ebook():')
        end = SOURCE.index('def page_photo_studio():', start)
        ebook_source = SOURCE[start:end]
        for source in expected:
            with self.subTest(source=source):
                self.assertIn(source, ebook_source)

        for phrase in (
            "Create your own digital book with chapters, research notes, personal stories and reflections.",
            "Chapter saved in encrypted form.",
            "Your eBook chapters are encrypted at rest. PDF exports are downloaded as readable documents.",
        ):
            with self.subTest(phrase=phrase):
                self.assertNotEqual(
                    translate_text(phrase, "Roman English"), phrase
                )

    def test_photo_studio_has_one_active_localized_implementation(self):
        self.assertEqual(
            SOURCE.count("def page_photo_studio():"),
            1,
        )
        start = SOURCE.index("def page_photo_studio():")
        end = SOURCE.index("# PART 7 PAGE REGISTRATION", start)
        photo_source = SOURCE[start:end]
        self.assertIn(
            'translate_text("Image could not be opened. Please try another image.", language)',
            photo_source,
        )
        self.assertIn(
            'format_func=lambda item: translate_text(item, language)',
            photo_source,
        )

    def test_photo_studio_page_uses_selected_language(self):
        expected = (
            'def page_photo_studio():',
            'language = ayna_active_language()',
            'translate_text("Upload a photo from your device", language)',
            'translate_text("Photo filter", language)',
            'format_func=lambda item: translate_text(item, language)',
            'translate_text("Brightness", language)',
            'translate_text("⬇️ Download edited photo", language)',
        )
        start = SOURCE.index('def page_photo_studio():')
        end = SOURCE.index('# PART 7 PAGE REGISTRATION', start)
        photo_source = SOURCE[start:end]
        for source in expected:
            with self.subTest(source=source):
                self.assertIn(source, photo_source)

        for phrase in (
            "Photo filters are visual editing effects. They do not identify personality, emotions, or mental health.",
            "Note: Cute Cat and Butterfly Dream currently apply color effects; automatic cat-ear placement, butterfly stickers, face tracking and background cutout are Advanced Stage features.",
        ):
            with self.subTest(phrase=phrase):
                self.assertNotEqual(
                    translate_text(phrase, "Roman English"), phrase
                )

    def test_staging_and_advanced_stage_pages_use_selected_language(self):
        expected = (
            'def page_advanced_stage():',
            'translate_text("Architecture Principles", language)',
            'translate_text(principle, language)',
            'def page_staging_feature_status():',
            'translate_text("Feature audit", language)',
            'translate_text(feature, language)',
            'translate_text(status, language)',
            'translate_text(detail, language)',
            'translate_text("Release gates", language)',
        )
        for source in expected:
            with self.subTest(source=source):
                self.assertIn(source, SOURCE)

        for phrase in (
            "Advanced Stage is a planned expansion. The Initial Stage remains separate and independent.",
            "This is a development preview. Do not enter real personal, health, journal, payment, or account information. Staging credentials and a separate test database must be configured before live testing.",
            "Owner approval before production release: required",
        ):
            with self.subTest(phrase=phrase):
                self.assertNotEqual(
                    translate_text(phrase, "Roman English"), phrase
                )

    def test_sidebar_language_preference_and_navigation_are_localized(self):
        expected = (
            'def neurolens_render_sidebar():',
            'translate_text("Language preference / Zubaan", saved_language)',
            'translate_text("Choose Roman English or English. Signed-in preferences are saved to your account.",',
            'translate_text("Language preference could not be saved. Please try again.",',
            'translate_text("Scientific terms may remain in English to preserve accuracy.",',
            'translate_text("Navigate NeuroLens", selected_language)',
            'format_func=lambda page: translate_text(page, selected_language)',
            'translate_text("Initial Stage and Advanced Stage are kept as separate feature areas.",',
        )
        for source in expected:
            with self.subTest(source=source):
                self.assertIn(source, SOURCE)

        for phrase in (
            "Language preference / Zubaan",
            "Choose Roman English or English. Signed-in preferences are saved to your account.",
            "Language preference could not be saved. Please try again.",
            "Scientific terms may remain in English to preserve accuracy.",
            "Navigate NeuroLens",
            "Initial Stage and Advanced Stage are kept as separate feature areas.",
        ):
            with self.subTest(phrase=phrase):
                self.assertNotEqual(
                    translate_text(phrase, "Roman English"), phrase
                )

    def test_owner_control_center_uses_selected_language(self):
        expected = (
            'def page_owner_control_center():',
            'language = ayna_active_language()',
            'translate_text("Platform overview, operational monitoring and management", language)',
            'translate_text("Registered Users", language)',
            'translate_text("Staff Access Management", language)',
            'translate_text("Refresh Owner Dashboard", language)',
            'translate_text(feature, language)',
        )
        start = SOURCE.index('def page_owner_control_center():')
        end = SOURCE.index('# PART 13 — STAFF WORKSPACE & ROLE-BASED ACCESS', start)
        owner_source = SOURCE[start:end]
        for source in expected:
            with self.subTest(source=source):
                self.assertIn(source, owner_source)

        for phrase in (
            "Platform overview, operational monitoring and management",
            "This view shows basic account information only. It does not provide access to private journal entries.",
            "This dashboard does not replace database-level security, Supabase RLS policies, server-side authorization or security audits.",
            "These features are roadmap previews, not claims that the Advanced Stage is already operational.",
        ):
            with self.subTest(phrase=phrase):
                self.assertNotEqual(
                    translate_text(phrase, "Roman English"), phrase
                )


    def test_staff_workspace_uses_selected_language(self):
        start = SOURCE.index('def page_staff_workspace():')
        end = SOURCE.index('# PART 14', start)
        staff_source = SOURCE[start:end]
        expected = (
            'language = ayna_active_language()',
            'translate_text("Role-based workspace for platform operations", language)',
            'translate_text("Your Permissions", language)',
            'translate_text("Assigned Tasks", language)',
            'translate_text("Team Directory", language)',
            'format_func=lambda item: translate_text(item, language)',
            'Staff workspace does not provide access to private journals',
        )
        for source in expected:
            with self.subTest(source=source):
                self.assertIn(source, staff_source)

        for phrase in (
            "Role-based workspace for platform operations",
            "Your Permissions",
            "Assigned Tasks",
            "Staff workspace does not provide access to private journals, healing reflections, passwords or private AI conversations.",
            "In Progress",
            "Completed",
        ):
            with self.subTest(phrase=phrase):
                self.assertNotEqual(
                    translate_text(phrase, "Roman English"), phrase
                )

    def test_unknown_page_copy_is_preserved_until_reviewed(self):
        technical_copy = "Cortico-striato-thalamo-cortical circuit"
        self.assertEqual(
            translate_text(technical_copy, "Roman English"), technical_copy
        )


    def test_welcome_advanced_stage_preview_and_footer_use_selected_language(self):
        for phrase in (
            "Future extensions will include advanced NeuroSocial, 3D brain simulations, hardware integrations, research tools and expanded Ayna AI capabilities.",
            "Status: Planned / Preview",
            "NeuroLens | Created by Ayna Jaffri | Explore cognition, behavior & the brain",
        ):
            with self.subTest(phrase=phrase):
                self.assertIn(phrase, ROMAN_ENGLISH)
                self.assertNotEqual(
                    translate_text(phrase, "Roman English"), phrase
                )

    def test_brain_explorer_region_content_has_roman_english_translations(self):
        phrases = (
            "The prefrontal cortex contributes to executive functions, including planning, working memory, decision-making and cognitive control.",
            "It interacts with other cortical and subcortical regions, including the basal ganglia and thalamus.",
            "The hippocampus is important for forming and retrieving episodic memories and for spatial and contextual learning.",
            "The striatum receives cortical and thalamic input and participates in selecting and learning actions.",
            "The anterior cingulate cortex contributes to monitoring actions, detecting conflict and evaluating the need for control.",
            "The amygdala contributes to emotional learning and the processing of biologically relevant stimuli.",
            "The thalamus is a major relay and integration structure connecting multiple brain networks.",
        )
        for phrase in phrases:
            with self.subTest(phrase=phrase):
                self.assertNotEqual(
                    translate_text(phrase, "Roman English"), phrase
                )

    def test_lab_and_challenge_disclaimer_cards_render_translated_html(self):
        for function_name, heading in (
            ("def page_lab():", "Neuroscience Learning Environment"),
            ("def page_cognitive_challenges():", "Learning and Self-Observation"),
        ):
            start = SOURCE.index(function_name)
            end = SOURCE.find("\ndef ", start + len(function_name))
            if end < 0:
                end = len(SOURCE)
            page_source = SOURCE[start:end]
            with self.subTest(function_name=function_name):
                self.assertIn('    st.markdown(\n        f"""', page_source)
                self.assertIn(
                    f'html.escape(translate_text("{heading}", language))',
                    page_source,
                )
    def test_interactive_lab_experiment_controls_are_in_translation_catalog(self):
        for phrase in ["Memory Sequence","Attention Detection","Stroop Control Task","Decision and Reward","Pattern Recognition","Start Memory Experiment","Hide Sequence","Submit Memory Answer","Enter exactly six digits.","Generate Attention Task","Check Attention Answer","Correct target detected!","Start Stroop Trial","Submit Stroop Answer","Correct ink color!","Save My Decision","Your decision has been recorded.","Generate Pattern","Check Pattern","Correct pattern!","Each number doubles.","Add 3 each time.","These are consecutive square numbers."]:
            self.assertIn(phrase, ROMAN_ENGLISH)

    def test_lab_experiment_headings_use_selected_language(self):
        for pattern in [
            r'translate_text\(\s*"Find the target letter X among distractors\.",\s*language\s*\)',
            r'translate_text\(\s*"Select the ink color, not the written word\.",\s*language\s*\)',
        ]:
            self.assertRegex(SOURCE, pattern)

        for phrase in [
            'translate_text("Memory Sequence", language)',
            'translate_text("Attention Detection", language)',
            'translate_text("Stroop Control Task", language)',
            'translate_text("Decision and Reward", language)',
            'translate_text("Pattern Recognition", language)',
        ]:
            self.assertIn(phrase, SOURCE)


    def test_private_vault_unlock_and_entry_validation_feedback_is_localized(self):
        for message in (
            "Encryption library is unavailable.",
            "Please log out and log in again before unlocking your private journal.",
            "Incorrect PIN.",
            "Create your private journal first.",
            "Vault could not be unlocked. Please try again.",
            "Vault could not be unlocked.",
            "Unlock your journal first.",
            "Entry must be text and no longer than 100,000 characters.",
            "Write something before saving.",
        ):
            with self.subTest(message=message):
                self.assertNotEqual(translate_text(message, "Roman English"), message)
                self.assertIn(message, ROMAN_ENGLISH)

    def test_private_vault_creation_and_recovery_feedback_is_localized(self):
        for message in (
            "Encryption library is not installed.",
            "PIN must contain 6 to 12 digits.",
            "A private vault already exists.",
            "Private vault could not be created. Please try again.",
            "Private journal created.",
            "Please login first.",
            "Please log out and log in again.",
            "New PIN must contain 6 to 12 digits.",
            "Too many attempts. Vault locked for 5 minutes.",
            "Incorrect recovery code.",
            "Private vault does not exist.",
            "PIN could not be changed. Please try again.",
            "PIN changed successfully.",
        ):
            with self.subTest(message=message):
                self.assertNotEqual(translate_text(message, "Roman English"), message)
                self.assertIn(message, ROMAN_ENGLISH)

    def test_private_journal_status_and_safety_messages_are_localized(self):
        for message in (
            "Private encryption is unavailable. Install cryptography before using this feature.",
            "PINs do not match.",
            "Save this recovery code somewhere safe. It will not be shown again.",
            "After saving the recovery code, unlock your journal using your PIN.",
            "Journal unlocked.",
            "Your private journal is unlocked.",
            "Your encrypted entry has been saved.",
            "Entry deleted.",
        ):
            with self.subTest(message=message):
                self.assertNotEqual(translate_text(message, "Roman English"), message)
                self.assertIn(message, ROMAN_ENGLISH)

    def test_lab_experiment_prompts_and_dynamic_feedback_are_localized(self):
        self.assertRegex(
            SOURCE,
            r'translate_text\(\s*"Memorize this sequence\. When you are ready, press Hide Sequence\.",\s*language,\s*\)',
        )
        for phrase in [
            'translate_text("Enter the six digits in the same order", language)',
            'translate_text("Enter the position of X (1–24)", language)',
            'format_func=lambda item: translate_text(item, language)',
            'translate_text("Which option would you choose?", language)',
            'translate_text("Why did you choose this option?", language)',
            'translate_text("Enter the next number", language)',
        ]:
            self.assertIn(phrase, SOURCE)



if __name__ == "__main__":
    unittest.main()
