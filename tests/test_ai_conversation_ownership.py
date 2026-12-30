"""Regression checks for Ayna AI conversation ownership scoping."""

import ast
import re
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / "app.py"


class AynaConversationOwnershipTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = APP.read_text(encoding="utf-8")
        cls.tree = ast.parse(cls.source)
        cls.functions = {
            node.name: node
            for node in cls.tree.body
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
        }

    def test_message_loader_requires_user_and_conversation_ids(self):
        node = self.functions["ayna_load_messages"]
        self.assertEqual(
            [arg.arg for arg in node.args.args],
            ["user_id", "conversation_id"],
        )
        code = ast.unparse(node)
        self.assertIn("c.user_id = ?", code)
        self.assertIn("m.user_id = ?", code)
        self.assertIn("INNER JOIN ai_conversations", code)

    def test_message_saver_inserts_owner_from_owned_conversation(self):
        node = self.functions["ayna_save_message"]
        self.assertEqual(
            [arg.arg for arg in node.args.args],
            ["user_id", "conversation_id", "role", "content"],
        )
        code = ast.unparse(node)
        self.assertIn("INSERT INTO ai_messages", code)
        self.assertIn("SELECT c.id, c.user_id", code)
        self.assertIn("c.id = ? AND c.user_id = ?", code)

    def test_login_guard_rejects_inconsistent_session_identity(self):
        node = self.functions["require_login"]
        code = ast.unparse(node)
        self.assertIn("user.get('id') != user_id", code)
        self.assertIn('st.session_state.authenticated = False', code)
        self.assertIn("clear_account_scoped_session_data()", code)

    def test_account_cleanup_removes_methodology_evidence_state(self):
        code = ast.unparse(self.functions["clear_account_scoped_session_data"])
        self.assertIn("rmb_evidence_records", code)
        self.assertIn("rmb_evidence_base", code)
        self.assertIn("rmb_draft", code)

    def test_private_session_clear_removes_encryption_key(self):
        node = self.functions["clear_private_session"]
        code = ast.unparse(node)
        self.assertIn("'private_master_key' in st.session_state", code)
        self.assertIn("del st.session_state['private_master_key']", code)

    def test_page_uses_user_scoped_message_helpers(self):
        node = self.functions["page_ayna_ai"]
        code = ast.unparse(node)
        self.assertIn("ayna_load_messages(user_id, conversation_id)", code)
        self.assertIn(
            "ayna_save_message(user_id, conversation_id, 'user', spoken_question)",
            code,
        )
        self.assertIn(
            "ayna_save_message(user_id, conversation_id, 'assistant', answer)",
            code,
        )


    def test_staff_task_reader_uses_database_role_and_permission(self):
        code = ast.unparse(self.functions["get_staff_tasks"])
        self.assertIn("actual_role = get_staff_role(user_id)", code)
        self.assertIn("staff_has_permission(user_id, 'view_tasks')", code)
        self.assertIn("if actual_role == 'Admin'", code)

    def test_staff_task_update_rechecks_permission_and_database_role(self):
        code = ast.unparse(self.functions["update_staff_task"])
        self.assertIn("actual_role = get_staff_role(user_id)", code)
        self.assertIn("staff_has_permission(user_id, 'update_tasks')", code)
        self.assertIn("assigned_to = ?", code)


    def test_staff_project_reader_checks_database_permission(self):
        code = ast.unparse(self.functions["get_staff_projects"])
        self.assertIn("staff_has_permission(user_id, 'view_projects')", code)
        self.assertIn("FROM research_projects", code)

    def test_staff_directory_reader_checks_database_permission(self):
        code = ast.unparse(self.functions["get_staff_directory"])
        self.assertIn("staff_has_permission(user_id, 'view_staff')", code)
        self.assertIn("staff_members.status = 'active'", code)
        self.assertIn("JOIN users", code)

    def test_staff_workspace_uses_permission_checked_readers(self):
        code = ast.unparse(self.functions["page_staff_workspace"])
        self.assertIn("get_staff_projects(user_id)", code)
        self.assertIn("get_staff_directory(user_id)", code)



    def test_research_bookmark_validates_and_checks_duplicates_per_user(self):
        code = ast.unparse(self.functions["save_research_bookmark"])
        self.assertIn("if not require_login()", code)
        self.assertIn("WHERE user_id = ? AND article_url = ?", code)
        self.assertIn("LOWER(TRIM(title))", code)
        self.assertIn("research_bookmark_saved", code)

    def test_research_library_reports_bookmark_failure(self):
        code = ast.unparse(self.functions["page_research_library"])
        self.assertIn("success, message = save_research_bookmark", code)
        self.assertIn("st.warning(message)", code)


    def test_research_bookmark_delete_is_owner_scoped_and_audited(self):
        code = ast.unparse(self.functions["delete_research_bookmark"])
        self.assertIn("if not require_login()", code)
        self.assertIn("DELETE FROM research_bookmarks", code)
        self.assertIn("WHERE id = ? AND user_id = ?", code)
        self.assertIn("research_bookmark_deleted", code)

    def test_research_library_exposes_owner_scoped_delete_action(self):
        code = ast.unparse(self.functions["page_research_library"])
        self.assertIn("delete_research_bookmark(item['id'])", code)
        self.assertIn("st.rerun()", code)



    def test_research_planning_workspace_has_core_protocol_sections(self):
        code = ast.unparse(self.functions["page_research_planning_workspace"])
        for field in (
            "rpw_topic", "rpw_gap", "rpw_question", "rpw_aim",
            "rpw_design", "rpw_methods", "rpw_limitations", "rpw_ethics",
        ):
            self.assertIn(field, code)
        self.assertIn("st.download_button", code)
        self.assertIn("session", code.lower())

    def test_research_planning_workspace_is_routed_in_navigation(self):
        code = ast.unparse(self.tree)
        self.assertIn("'Research Planning Workspace'", code)
        self.assertIn("page_research_planning_workspace", code)



    def test_literature_matrix_uses_research_results_and_captures_critical_notes(self):
        code = ast.unparse(self.functions["page_literature_review_matrix"])
        self.assertIn("st.session_state.get('research_results', [])", code)
        self.assertIn("Study design / methods", code)
        self.assertIn("Main findings", code)
        self.assertIn("Limitations / uncertainties", code)
        self.assertIn("Relevance to your research question", code)
        self.assertIn("st.download_button", code)

    def test_literature_matrix_is_available_in_navigation(self):
        code = ast.unparse(self.tree)
        self.assertIn("'Literature Review Matrix'", code)
        self.assertIn("page_literature_review_matrix", code)



    def test_research_gap_analyzer_requires_evidence_review_and_exports_notes(self):
        code = ast.unparse(self.functions["page_research_gap_analyzer"])
        self.assertIn("research_results", code)
        self.assertIn("Limitations explicitly reported by the authors", code)
        self.assertIn("What remains uncertain or was not answered?", code)
        self.assertIn("Contradictions with other papers", code)
        self.assertIn("st.download_button", code)
        self.assertIn("not an automated", code.lower())

    def test_research_gap_analyzer_is_routed_in_navigation(self):
        code = ast.unparse(self.tree)
        self.assertIn("'Research Gap Analyzer'", code)
        self.assertIn("page_research_gap_analyzer", code)


    def test_methodology_builder_covers_core_methods_and_exports_draft(self):
        code = ast.unparse(self.functions["page_research_methodology_builder"])
        for field in (
            "Research question", "Study design", "Sampling strategy and recruitment",
            "Sample-size rationale", "Inclusion criteria", "Exclusion criteria",
            "Key constructs / variables and operational definitions",
            "Analysis plan (qualitative / quantitative / mixed)",
            "Potential bias, confounding and mitigation",
            "Ethics, consent, privacy, security and data retention",
        ):
            self.assertIn(field, code)
        self.assertIn("st.download_button", code)
        self.assertIn("does not determine the correct design automatically", code)

    def test_methodology_builder_imports_saved_gap_evidence_and_exports_it(self):
        code = ast.unparse(self.functions["page_research_methodology_builder"])
        self.assertIn("st.session_state.get('rga_appraisals', {})", code)
        self.assertIn("Import saved research-gap evidence", code)
        self.assertIn("rmb_evidence_base", code)
        self.assertIn("evidence_base", code)
        self.assertIn("Evidence base and research-gap rationale", code)
        self.assertIn("linked_questions", code)
        self.assertIn("linked_objectives", code)

    def test_methodology_builder_audits_evidence_traceability(self):
        code = ast.unparse(self.functions["page_research_methodology_builder"])
        self.assertIn("_evidence_traceability_warnings", code)
        self.assertIn("source_identifier", code)
        self.assertIn("gap_statement", code)
        self.assertIn("evidence_role", code)
        self.assertIn("evidence_records", code)
        self.assertIn("Linked evidence appraisal register", code)
        self.assertIn("Evidence traceability review", code)

    def test_manuscript_builder_imports_methodology_and_evidence_register(self):
        code = ast.unparse(self.functions["page_manuscript_builder"])
        self.assertIn("rmb_draft", code)
        self.assertIn("Import Methodology Builder Draft", code)
        self.assertIn("evidence_records", code)
        self.assertIn("mb_evidence_traceability", code)
        self.assertIn("Evidence traceability register", code)

    def test_manuscript_builder_has_structured_statistical_reporting(self):
        manuscript_code = ast.unparse(self.functions["page_manuscript_builder"])
        cleanup_code = ast.unparse(self.functions["clear_account_scoped_session_data"])
        for fragment in (
            "Statistical results reporting",
            "mb_stat_result_type",
            "mb_stat_test",
            "mb_stat_estimate",
            "mb_stat_ci",
            "mb_stat_p",
            "mb_stat_effect_size",
            "mb_stat_missing_data",
            "mb_stat_deviations",
            "statistical_report",
            "Statistical results reporting",
        ):
            self.assertIn(fragment, manuscript_code)
        for key in (
            "mb_stat_result_type", "mb_stat_test", "mb_stat_estimate",
            "mb_stat_ci", "mb_stat_p", "mb_stat_effect_size",
            "mb_stat_missing_data", "mb_stat_deviations",
        ):
            self.assertIn(key, cleanup_code)

    def test_manuscript_table_builder_validates_and_formats_rows(self):
        node = self.functions["_build_manuscript_table_markdown"]
        namespace = {}
        exec(compile(ast.Module(body=[node], type_ignores=[]), "<table-helper>", "exec"), namespace)
        build = namespace["_build_manuscript_table_markdown"]
        markdown, error = build(
            "Table 1. Sample characteristics",
            "Characteristic; Group A; Group B",
            "Age; 34; 35\nFemale, n (%); 24 (60); 22 (55)",
        )
        self.assertEqual(error, "")
        self.assertIn("| Characteristic | Group A | Group B |", markdown)
        self.assertIn("| Age | 34 | 35 |", markdown)
        invalid, message = build("Table 1", "A; B", "one;two;three")
        self.assertEqual(invalid, "")
        self.assertIn("expected 2", message)

    def test_manuscript_tables_and_figure_legends_are_exported_and_cleared(self):
        code = ast.unparse(self.functions["page_manuscript_builder"])
        cleanup = ast.unparse(self.functions["clear_account_scoped_session_data"])
        self.assertIn("_build_manuscript_table_markdown", code)
        self.assertIn("## Tables", code)
        self.assertIn("## Figure legends", code)
        for key in ("mb_table_title", "mb_table_headers", "mb_table_rows", "mb_figure_legends"):
            self.assertIn(key, cleanup)

    def test_manuscript_exports_statistical_results_and_reporting_guideline(self):
        code = ast.unparse(self.functions["page_manuscript_builder"])
        self.assertIn("statistical_report", code)
        self.assertIn("Statistical results reporting", code)
        self.assertIn("mb_reporting_guideline", code)
        self.assertIn("mb_guideline_checked", code)
        self.assertIn("CONSORT", code)
        self.assertIn("STROBE", code)
        self.assertIn("PRISMA", code)
        cleanup = ast.unparse(self.functions["clear_account_scoped_session_data"])
        self.assertIn("mb_reporting_guideline", cleanup)
        self.assertIn("mb_guideline_checked", cleanup)

    def test_data_analysis_exports_descriptive_summary_to_manuscript(self):
        analysis_code = ast.unparse(self.functions["page_data_analysis_workspace"])
        manuscript_code = ast.unparse(self.functions["page_manuscript_builder"])
        helper_code = ast.unparse(self.functions["_store_descriptive_results_for_manuscript"])
        self.assertIn("_store_descriptive_results_for_manuscript", analysis_code)
        self.assertNotIn("st.session_state", analysis_code)
        self.assertIn("daw_manuscript_results_summary", helper_code)
        self.assertIn("Prepare descriptive results summary for manuscript", analysis_code)
        self.assertIn("numeric.describe()", analysis_code)
        self.assertIn("Import descriptive results from Data Analysis Workspace", manuscript_code)
        self.assertIn("mb_results", manuscript_code)
        cleanup_code = ast.unparse(self.functions["clear_account_scoped_session_data"])
        self.assertIn("daw_manuscript_results_summary", cleanup_code)

    def test_methodology_builder_is_routed_in_navigation(self):
        code = ast.unparse(self.tree)
        self.assertIn("'Research Methodology Builder'", code)
        self.assertIn("page_research_methodology_builder", code)


    def test_data_analysis_workspace_limits_and_documents_exploratory_results(self):
        code = ast.unparse(self.functions["page_data_analysis_workspace"])
        self.assertIn("st.file_uploader", code)
        self.assertIn("uploaded.size > 10 * 1024 * 1024", code)
        self.assertIn("100000", code)
        self.assertIn("numeric.describe().T", code)
        self.assertIn("numeric.corr()", code)
        self.assertIn("not upload identifiable or confidential", code.lower())

    def test_data_analysis_workspace_is_routed_in_navigation(self):
        code = ast.unparse(self.tree)
        self.assertIn("'Data Analysis & Results Workspace'", code)
        self.assertIn("page_data_analysis_workspace", code)


    def test_results_report_generator_captures_core_sections_and_exports_markdown(self):
        code = ast.unparse(self.functions["page_results_report_generator"])
        for field in (
            "Research question", "Study design and setting", "Analysis methods",
            "Verified results", "Interpretation", "Limitations and alternative explanations",
            "References",
        ):
            self.assertIn(field, code)
        self.assertIn("st.download_button", code)
        self.assertIn("does not generate or verify scientific findings", code.lower())
        self.assertIn("all(required)", code)

    def test_results_report_generator_is_routed_in_navigation(self):
        code = ast.unparse(self.tree)
        self.assertIn("'Results Interpretation & Report Generator'", code)
        self.assertIn("page_results_report_generator", code)


    def test_manuscript_builder_has_sections_checklist_and_markdown_export(self):
        code = ast.unparse(self.functions["page_manuscript_builder"])
        for field in (
            "Abstract", "Introduction", "Methods", "Results", "Discussion",
            "Conclusion", "Declarations", "References",
            "Submission-readiness checklist",
        ):
            self.assertIn(field, code)
        self.assertIn("st.download_button", code)
        self.assertIn("st.checkbox", code)
        self.assertIn("not a peer review", code.lower())

    def test_manuscript_builder_is_routed_in_navigation(self):
        code = ast.unparse(self.tree)
        self.assertIn("'Research Publication & Manuscript Builder'", code)
        self.assertIn("page_manuscript_builder", code)


    def test_research_ethics_governance_covers_core_safeguards_and_exports(self):
        code = ast.unparse(self.functions["page_research_ethics_governance"])
        for field in (
            "Consent process", "Privacy and confidentiality", "Data storage",
            "Data sharing", "Risks and burdens", "Required reviews and approval status",
            "Governance readiness checklist",
        ):
            self.assertIn(field, code)
        self.assertIn("st.download_button", code)
        self.assertIn("does not grant", code.lower())
        self.assertIn("st.checkbox", code)

    def test_research_ethics_governance_is_routed_in_navigation(self):
        code = ast.unparse(self.tree)
        self.assertIn("'Research Ethics & Study Governance Center'", code)
        self.assertIn("page_research_ethics_governance", code)


    def test_research_collaboration_workspace_captures_scope_roles_tasks_and_terms(self):
        code = ast.unparse(self.functions["page_research_collaboration_workspace"])
        for field in (
            "Project objective and expected output", "Scope and boundaries",
            "Agreed terms", "Team roles", "Tasks and milestones",
            "Contribution log", "Risks and dependencies",
        ):
            self.assertIn(field, code)
        self.assertIn("st.download_button", code)
        self.assertIn("session-only", code.lower())
        self.assertIn("authorship", code.lower())

    def test_research_collaboration_workspace_is_routed_in_navigation(self):
        code = ast.unparse(self.tree)
        self.assertIn("'Research Collaboration & Team Workspace'", code)
        self.assertIn("page_research_collaboration_workspace", code)



    def test_research_data_visualization_studio_supports_exploratory_charts(self):
        code = ast.unparse(self.functions["page_research_data_visualization_studio"])
        for phrase in (
            "Histogram / distribution", "Box plot", "Scatter plot",
            "Group mean comparison", "dropna", "they do not establish causation",
            "100000", "10 * 1024 * 1024",
        ):
            self.assertIn(phrase.lower(), code.lower())
        self.assertIn("st.plotly_chart", code)
        self.assertIn("st.file_uploader", code)

    def test_research_data_visualization_studio_is_routed_in_navigation(self):
        code = ast.unparse(self.tree)
        self.assertIn("'Research Data Visualization Studio'", code)
        self.assertIn("page_research_data_visualization_studio", code)


    def test_research_data_quality_center_checks_missing_duplicates_and_ranges(self):
        code = ast.unparse(self.functions["page_research_data_quality_validation_center"])
        for phrase in (
            "Missing count", "Missing percent", "Constant column",
            "duplicated", "Optional numeric range checks",
            "out_of_range", "Download column quality report",
        ):
            self.assertIn(phrase.lower(), code.lower())
        self.assertIn("st.download_button", code)
        self.assertIn("st.file_uploader", code)

    def test_research_data_quality_center_is_routed_in_navigation(self):
        code = ast.unparse(self.tree)
        self.assertIn("'Research Data Quality & Validation Center'", code)
        self.assertIn("page_research_data_quality_validation_center", code)


    def test_statistics_workspace_has_descriptive_and_limited_tests(self):
        code = ast.unparse(self.functions["page_research_statistics_hypothesis_workspace"])
        for phrase in (
            "Descriptive statistics", "Independent-groups t-test",
            "Mann–Whitney U test", "Pearson correlation",
            "ttest_ind", "mannwhitneyu", "pearsonr",
            "does not establish causation", "100000",
        ):
            self.assertIn(phrase.lower(), code.lower())
        self.assertIn("st.file_uploader", code)
        self.assertIn("scipy_stats is None", code)

    def test_statistics_workspace_is_routed_in_navigation(self):
        code = ast.unparse(self.tree)
        self.assertIn("'Research Statistics & Hypothesis Testing Workspace'", code)
        self.assertIn("page_research_statistics_hypothesis_workspace", code)


    def test_evidence_synthesis_workspace_tracks_screening_and_study_extraction(self):
        code = ast.unparse(self.functions["page_research_evidence_synthesis_workspace"])
        for phrase in (
            "Inclusion criteria", "Exclusion criteria", "Screening decision",
            "Main findings", "Limitations reported by the study",
            "Records identified", "Duplicates removed", "Studies included",
            "Download study extraction table", "Clear session study records",
        ):
            self.assertIn(phrase.lower(), code.lower())
        self.assertIn("st.form_submit_button", code)
        self.assertIn("st.download_button", code)

    def test_evidence_synthesis_workspace_is_routed_in_navigation(self):
        code = ast.unparse(self.tree)
        self.assertIn("'Research Evidence Synthesis & Systematic Review Workspace'", code)
        self.assertIn("page_research_evidence_synthesis_workspace", code)


    def test_reference_citation_manager_validates_and_exports_references(self):
        code = ast.unparse(self.functions["page_research_reference_citation_manager"])
        for phrase in (
            "Title *", "Authors", "Publication year", "DOI",
            "Stable URL", "same title, authors and year",
            "Download references as CSV", "Download BibTeX file",
            "APA-style draft", "session-only",
        ):
            self.assertIn(phrase.lower(), code.lower())
        self.assertIn("st.form_submit_button", code)
        self.assertIn("st.download_button", code)

    def test_reference_citation_manager_is_routed_in_navigation(self):
        code = ast.unparse(self.tree)
        self.assertIn("'Research Reference & Citation Manager'", code)
        self.assertIn("page_research_reference_citation_manager", code)


    def test_research_knowledge_graph_adds_nodes_edges_and_exports(self):
        code = ast.unparse(self.functions["page_research_knowledge_graph"])
        for phrase in (
            "Concept / paper / brain region name",
            "Relationship (e.g., modulates",
            "Evidence note / citation",
            "Export concepts (CSV)",
            "Export relationships (CSV)",
            "Remove selected concept and its links",
            "manually curated concept map",
        ):
            self.assertIn(phrase.lower(), code.lower())
        self.assertIn("st.graphviz_chart", code)
        self.assertIn("st.form_submit_button", code)

    def test_research_knowledge_graph_is_routed_in_navigation(self):
        code = ast.unparse(self.tree)
        self.assertIn("'Research Knowledge Graph & Concept Mapping'", code)
        self.assertIn("page_research_knowledge_graph", code)


    def test_protocol_preregistration_builder_contains_core_protocol_sections(self):
        code = ast.unparse(self.functions["page_research_protocol_preregistration_builder"])
        for phrase in (
            "Primary objective", "Primary hypothesis / research question",
            "Sample size and justification", "Primary outcome",
            "Statistical / qualitative analysis plan", "Missing data and attrition handling",
            "Ethics review, consent and participant safeguards",
            "Data management, privacy and sharing plan",
            "Intended registry / repository", "not proof of registration",
        ):
            self.assertIn(phrase.lower(), code.lower())
        self.assertIn("st.download_button", code)
        self.assertIn("st.progress", code)

    def test_protocol_preregistration_builder_is_routed_in_navigation(self):
        code = ast.unparse(self.tree)
        self.assertIn("'Research Protocol & Preregistration Builder'", code)
        self.assertIn("page_research_protocol_preregistration_builder", code)


    def test_quality_appraisal_center_records_domains_and_exports(self):
        code = ast.unparse(self.functions["page_research_quality_appraisal_center"])
        for phrase in (
            "Cochrane RoB 2", "ROBINS-I", "Newcastle–Ottawa Scale",
            "QUADAS-2", "Domain", "supporting evidence",
            "Export appraisal records", "Export detailed appraisal notes",
            "not a validated appraisal instrument",
        ):
            self.assertIn(phrase.lower(), code.lower())
        self.assertIn("st.form_submit_button", code)
        self.assertIn("st.download_button", code)

    def test_quality_appraisal_center_is_routed_in_navigation(self):
        code = ast.unparse(self.tree)
        self.assertIn("'Research Quality Appraisal & Risk of Bias Center'", code)
        self.assertIn("page_research_quality_appraisal_center", code)


    def test_data_dictionary_builder_records_variable_metadata_and_exports(self):
        code = ast.unparse(self.functions["page_research_data_dictionary_builder"])
        for phrase in (
            "Variable name *", "Definition / what does it represent?",
            "Allowed values / category codes", "Missing-value codes",
            "Measurement source / instrument", "Validation rules / acceptable range",
            "Download data dictionary", "Download detailed codebook",
            "session only",
        ):
            self.assertIn(phrase.lower(), code.lower())
        self.assertIn("st.form_submit_button", code)
        self.assertIn("st.download_button", code)

    def test_data_dictionary_builder_is_routed_in_navigation(self):
        code = ast.unparse(self.tree)
        self.assertIn("'Research Data Dictionary & Variable Codebook Builder'", code)
        self.assertIn("page_research_data_dictionary_builder", code)


    def test_survey_questionnaire_designer_captures_and_exports_question_metadata(self):
        code = ast.unparse(self.functions["page_research_survey_questionnaire_designer"])
        for phrase in (
            "Question wording *", "Response format", "Response options",
            "Construct / variable measured", "Pre-fieldwork quality checklist",
            "Download questionnaire draft", "session only",
        ):
            self.assertIn(phrase.lower(), code.lower())
        self.assertIn("st.form_submit_button", code)
        self.assertIn("st.download_button", code)
        self.assertIn("casefold", code)

    def test_survey_questionnaire_designer_is_routed_in_navigation(self):
        code = ast.unparse(self.tree)
        self.assertIn("'Research Survey & Questionnaire Designer'", code)
        self.assertIn("page_research_survey_questionnaire_designer", code)



    def test_instrument_scoring_documentation_records_item_rules(self):
        code = ast.unparse(self.functions["page_research_instrument_scoring_documentation"])
        for phrase in (
            "Item label / number *", "Response format", "Response anchors / coding",
            "Item direction", "Missing-response rule", "Scoring documentation checklist",
            "Download instrument documentation", "session-only",
        ):
            self.assertIn(phrase.casefold(), code.casefold())
        self.assertIn("st.form_submit_button", code)
        self.assertIn("st.download_button", code)
        self.assertIn("casefold", code)

    def test_instrument_scoring_documentation_is_routed_in_navigation(self):
        code = ast.unparse(self.tree)
        self.assertIn("'Research Instrument Scoring & Scale Documentation'", code)
        self.assertIn("page_research_instrument_scoring_documentation", code)


    def test_data_management_plan_covers_lifecycle_and_export(self):
        code = ast.unparse(self.functions["page_research_data_management_sharing_plan"])
        for phrase in (
            "Data types expected", "Collection / acquisition method",
            "Approved storage location and backup approach",
            "Who may access the data", "Security controls",
            "De-identification / pseudonymisation approach",
            "Retention period", "What may be shared",
            "Consent, ethics, legal and data-use restrictions",
            "Download data management plan", "session",
        ):
            self.assertIn(phrase.casefold(), code.casefold())
        self.assertIn("st.download_button", code)
        self.assertIn("st.progress", code)

    def test_data_management_plan_is_routed_in_navigation(self):
        code = ast.unparse(self.tree)
        self.assertIn("'Research Data Management & Sharing Plan'", code)
        self.assertIn("page_research_data_management_sharing_plan", code)


    def test_participant_recruitment_workspace_captures_eligibility_and_safeguards(self):
        code = ast.unparse(self.functions["page_research_participant_recruitment_workspace"])
        for phrase in (
            "Inclusion criteria", "Exclusion criteria", "Target population",
            "Recruitment sources", "Sampling approach", "Target sample size",
            "Consent process", "Privacy, confidentiality",
            "Support / referral pathway", "Recruitment readiness checklist",
            "Download recruitment and eligibility plan",
        ):
            self.assertIn(phrase.casefold(), code.casefold())
        self.assertIn("st.progress", code)
        self.assertIn("st.download_button", code)

    def test_participant_recruitment_workspace_is_routed_in_navigation(self):
        code = ast.unparse(self.tree)
        self.assertIn("'Research Participant Recruitment & Eligibility Workspace'", code)
        self.assertIn("page_research_participant_recruitment_workspace", code)


    def test_participant_information_consent_builder_documents_required_sections(self):
        code = ast.unparse(self.functions["page_research_participant_information_consent_builder"])
        for phrase in (
            "Why is this research being done?", "What will participation involve?",
            "Voluntary participation and withdrawal", "Foreseeable risks",
            "Potential benefits", "Confidentiality, data use",
            "Questions, complaints", "Consent statements",
            "Document readiness checklist", "Download participant information and consent draft",
        ):
            self.assertIn(phrase.casefold(), code.casefold())
        self.assertIn("st.checkbox", code)
        self.assertIn("st.progress", code)
        self.assertIn("st.download_button", code)

    def test_participant_information_consent_builder_is_routed_in_navigation(self):
        code = ast.unparse(self.tree)
        self.assertIn("'Research Participant Information & Consent Builder'", code)
        self.assertIn("page_research_participant_information_consent_builder", code)


    def test_participant_followup_planner_tracks_coded_visits_and_retention_safeguards(self):
        code = ast.unparse(self.functions["page_research_participant_followup_retention_planner"])
        for phrase in (
            "Participant study code", "Planned date", "Follow-up status",
            "Contact attempted", "Participant withdrew", "Retention and participant-care checklist",
            "approved protocol", "does not send", "session-only",
            "Download follow-up tracker", "Download follow-up and retention plan",
        ):
            self.assertIn(phrase.casefold(), code.casefold())
        self.assertIn("st.form_submit_button", code)
        self.assertIn("st.download_button", code)
        self.assertIn("st.dataframe", code)

    def test_participant_followup_planner_is_routed_in_navigation(self):
        code = ast.unparse(self.tree)
        self.assertIn("'Research Participant Follow-up & Retention Planner'", code)
        self.assertIn("page_research_participant_followup_retention_planner", code)


    def test_adverse_event_workspace_records_coded_events_and_reporting_safeguards(self):
        code = ast.unparse(self.functions["page_research_adverse_event_safety_monitoring"])
        for phrase in (
            "Participant study code", "Event date", "Adverse event",
            "Seriousness assessment status", "Expectedness review status",
            "Study relationship assessment", "Reporting status",
            "Safety reporting readiness checklist", "does not determine",
            "session-only", "Download safety event register",
        ):
            self.assertIn(phrase.casefold(), code.casefold())
        self.assertIn("st.form_submit_button", code)
        self.assertIn("st.dataframe", code)
        self.assertIn("st.download_button", code)

    def test_adverse_event_workspace_is_routed_in_navigation(self):
        code = ast.unparse(self.tree)
        self.assertIn("'Research Adverse Events & Safety Monitoring Workspace'", code)
        self.assertIn("page_research_adverse_event_safety_monitoring", code)

    def test_monitoring_evaluation_dashboard_tracks_milestones_indicators_and_review_notes(self):
        code = ast.unparse(self.functions["page_research_monitoring_evaluation_dashboard"])
        for phrase in (
            "Milestone / deliverable", "Target date", "Milestone status",
            "Monitoring indicators", "Operational definition", "Verification source",
            "Corrective actions", "Lessons learned", "session-only",
            "Download milestone tracker", "Download indicator register",
            "Download monitoring & evaluation review",
        ):
            self.assertIn(phrase.casefold(), code.casefold())
        self.assertIn("st.form_submit_button", code)
        self.assertIn("st.dataframe", code)
        self.assertIn("st.download_button", code)
        self.assertIn("date.fromisoformat", code)

    def test_monitoring_evaluation_dashboard_is_routed_in_navigation(self):
        code = ast.unparse(self.tree)
        self.assertIn("'Research Monitoring, Evaluation & Study Progress Dashboard'", code)
        self.assertIn("page_research_monitoring_evaluation_dashboard", code)

    def test_dissemination_planner_tracks_audiences_channels_and_safeguards(self):
        code = ast.unparse(self.functions["page_research_dissemination_knowledge_translation_planner"])
        for phrase in (
            "Target audience", "Output / channel", "Accessibility, language and inclusion plan",
            "Responsible communication safeguards", "Limitations, uncertainty",
            "Feedback and evaluation", "session-only",
            "Download dissemination activity register",
            "Download dissemination & knowledge translation plan",
        ):
            self.assertIn(phrase.casefold(), code.casefold())
        self.assertIn("st.form_submit_button", code)
        self.assertIn("st.dataframe", code)
        self.assertIn("st.download_button", code)
        self.assertIn("st.checkbox", code)

    def test_dissemination_planner_is_routed_in_navigation(self):
        code = ast.unparse(self.tree)
        self.assertIn("'Research Dissemination & Knowledge Translation Planner'", code)
        self.assertIn("page_research_dissemination_knowledge_translation_planner", code)

    def test_grant_builder_tracks_scientific_case_workpackages_and_budget(self):
        code = ast.unparse(self.functions["page_research_grant_funding_proposal_builder"])
        for phrase in (
            "Funding opportunity", "Research question, aims and objectives",
            "Work packages and milestones", "Budget category", "Unit cost",
            "Application readiness checklist", "currency", "session-only",
            "Download work package schedule", "Download draft budget",
            "Download grant proposal draft",
        ):
            self.assertIn(phrase.casefold(), code.casefold())
        self.assertIn("st.form_submit_button", code)
        self.assertIn("st.number_input", code)
        self.assertIn("st.dataframe", code)
        self.assertIn("st.download_button", code)

    def test_grant_builder_is_routed_in_navigation(self):
        code = ast.unparse(self.tree)
        self.assertIn("'Research Grant & Funding Proposal Builder'", code)
        self.assertIn("page_research_grant_funding_proposal_builder", code)


    def test_navigation_has_unique_pages_and_every_page_resolves(self):
        assignments = {
            node.targets[0].id: node.value
            for node in self.tree.body
            if isinstance(node, ast.Assign)
            and len(node.targets) == 1
            and isinstance(node.targets[0], ast.Name)
        }
        navigation = ast.literal_eval(assignments["NEUROLENS_NAVIGATION"])
        page_map = ast.literal_eval(assignments["NEUROLENS_PAGE_FUNCTIONS"])

        self.assertEqual(len(navigation), len(set(navigation)))
        self.assertEqual(set(navigation), set(page_map))

        for page_name, candidates in page_map.items():
            self.assertTrue(candidates, f"{page_name} has no function candidates")
            self.assertTrue(
                any(candidate in self.functions for candidate in candidates),
                f"{page_name} has no defined page function",
            )

    def test_page_resolver_uses_first_available_callable_candidate(self):
        code = ast.unparse(self.functions["neurolens_find_page_function"])
        self.assertIn("NEUROLENS_PAGE_FUNCTIONS.get(page_name, ())", code)
        self.assertIn("globals().get(function_name)", code)
        self.assertIn("if callable(function)", code)
        self.assertIn("return function", code)
        self.assertIn("return None", code)

    def test_page_renderer_handles_missing_page_and_isolates_page_errors(self):
        code = ast.unparse(self.functions["neurolens_render_current_page"])
        self.assertIn("neurolens_find_page_function(page_name)", code)
        self.assertIn("if not callable(page_function)", code)
        self.assertIn("st.warning", code)
        self.assertIn("page_function()", code)
        self.assertIn("st.session_state['last_error']", code)


    def test_csv_research_workspaces_share_privacy_and_dataset_limits(self):
        page_names = (
            "page_data_analysis_workspace",
            "page_research_data_visualization_studio",
            "page_research_data_quality_validation_center",
        )
        for page_name in page_names:
            with self.subTest(page=page_name):
                code = ast.unparse(self.functions[page_name]).casefold()
                self.assertIn("de-identified", code)
                self.assertIn("10 * 1024 * 1024", code)
                self.assertIn("100000", code)
                self.assertIn("200", code)
                self.assertIn("pd.read_csv(uploaded)", code)

    def test_data_quality_report_exports_column_level_csv(self):
        code = ast.unparse(self.functions["page_research_data_quality_validation_center"])
        self.assertIn("quality.to_csv(index=False)", code)
        self.assertIn("neurolens_data_quality_report.csv", code)
        self.assertIn("mime='text/csv'", code)
        self.assertIn("st.download_button", code)


    def test_csv_upload_workspaces_do_not_store_uploaded_data_in_session_state(self):
        page_names = (
            "page_data_analysis_workspace",
            "page_research_data_visualization_studio",
            "page_research_data_quality_validation_center",
        )
        for page_name in page_names:
            with self.subTest(page=page_name):
                code = ast.unparse(self.functions[page_name])
                self.assertNotIn("st.session_state", code)
                self.assertIn("pd.read_csv(uploaded)", code)
                self.assertIn("uploaded.size > 10 * 1024 * 1024", code)

    def test_data_quality_export_includes_missingness_and_constant_column_flags(self):
        code = ast.unparse(self.functions["page_research_data_quality_validation_center"])
        for field in (
            "Missing count", "Missing percent", "Unique non-missing",
            "Constant column", "duplicate_count",
        ):
            self.assertIn(field, code)
        self.assertIn("frame.duplicated().sum()", code)
        self.assertIn("Do not remove them without checking", code)


    def test_research_csv_exports_are_utf8_and_exclude_dataframe_index(self):
        page_names = (
            "page_research_evidence_synthesis_workspace",
            "page_research_reference_citation_manager",
            "page_research_knowledge_graph",
            "page_research_quality_appraisal_center",
            "page_research_data_dictionary_builder",
            "page_research_participant_followup_retention_planner",
            "page_research_adverse_event_safety_monitoring",
            "page_research_monitoring_evaluation_dashboard",
            "page_research_dissemination_knowledge_translation_planner",
            "page_research_grant_funding_proposal_builder",
        )
        for page_name in page_names:
            with self.subTest(page=page_name):
                code = ast.unparse(self.functions[page_name])
                self.assertIn("to_csv(index=False)", code)
                self.assertIn("encode('utf-8')", code)
                self.assertIn("st.download_button", code)


    def test_login_password_is_cleared_from_session_state(self):
        account_code = ast.unparse(self.functions["page_account"])
        login_guard_code = ast.unparse(self.functions["require_login"])
        self.assertGreaterEqual(
            account_code.count("st.session_state.pop('account_login_password', None)"),
            2,
        )
        self.assertIn(
            "st.session_state.pop('account_login_password', None)",
            login_guard_code,
        )


    def test_private_ask_ayna_requires_valid_authenticated_session(self):
        page_code = ast.unparse(self.functions["page_private_ask_ayna"])
        self.assertIn("require_login()", page_code)
        self.assertNotIn('st.session_state.get("user")', page_code)

    def test_private_ask_ayna_history_cleared_on_logout_and_invalid_session(self):
        account_code = ast.unparse(self.functions["page_account"])
        login_guard_code = ast.unparse(self.functions["require_login"])
        cleanup_code = ast.unparse(
            self.functions["clear_account_scoped_session_data"]
        )
        self.assertGreaterEqual(
            account_code.count("clear_account_scoped_session_data()"),
            2,
        )
        self.assertIn("clear_account_scoped_session_data()", login_guard_code)
        self.assertIn("'private_ayna_messages'", cleanup_code)


    def test_private_journal_clears_pin_and_recovery_inputs_when_locked(self):
        clear_code = ast.unparse(self.functions["clear_private_session"])
        for key in (
            "journal_new_pin",
            "journal_confirm_pin",
            "journal_unlock_pin",
            "journal_recovery_code",
            "journal_recovery_new_pin",
        ):
            with self.subTest(key=key):
                self.assertIn(f"'{key}'", clear_code)
        self.assertIn("st.session_state.pop", clear_code)

    def test_private_journal_requires_authenticated_account(self):
        page_code = ast.unparse(self.functions["page_private_journal"])
        self.assertIn("require_login()", page_code)


    def test_neurosocial_requires_valid_authenticated_session(self):
        page_code = ast.unparse(self.functions["page_neurosocial"])
        self.assertIn("require_login()", page_code)
        self.assertNotIn('st.session_state.get("user")', page_code)

    def test_neurosocial_drafts_clear_on_logout_and_invalid_session(self):
        account_code = ast.unparse(self.functions["page_account"])
        login_guard_code = ast.unparse(self.functions["require_login"])
        cleanup_code = ast.unparse(
            self.functions["clear_account_scoped_session_data"]
        )
        self.assertGreaterEqual(
            account_code.count("clear_account_scoped_session_data()"),
            2,
        )
        self.assertIn("clear_account_scoped_session_data()", login_guard_code)
        self.assertIn("'neurosocial_drafts'", cleanup_code)


    def test_account_session_cleanup_clears_transient_personal_workspaces(self):
        cleanup_code = ast.unparse(
            self.functions["clear_account_scoped_session_data"]
        )
        expected_keys = (
            "ai_messages",
            "ai_requests",
            "health_log",
            "private_ayna_messages",
            "neurosocial_drafts",
            "forum_notes",
            "ayna_chat_messages",
            "rga_appraisals",
            "rmb_draft",
            "rpw_plan",
            "healing_checkins",
            "healing_reflections",
            "latest_self_reflection",
            "ayna_conversation_id",
            "healing_prompt_answer",
            "mood_behaviour_summary",
            "mood_behaviour_context",
            "research_summary_text",
            "memory_sequence",
            "memory_started",
            "memory_submitted",
            "attention_grid",
            "attention_target",
            "pattern_task",
            "stroop_word",
            "stroop_ink",
            "challenge_results",
            "pfr_records",
            "aesm_events",
            "rme_milestones",
            "rme_indicators",
            "rdkt_activities",
            "rgfp_workpackages",
            "rgfp_budget",
        )
        for key in expected_keys:
            with self.subTest(key=key):
                self.assertIn(f"'{key}'", cleanup_code)
        self.assertIn("clear_private_session()", cleanup_code)

    def test_account_session_cleanup_runs_on_login_logout_and_invalid_session(self):
        account_code = ast.unparse(self.functions["page_account"])
        login_guard_code = ast.unparse(self.functions["require_login"])
        self.assertGreaterEqual(
            account_code.count("clear_account_scoped_session_data()"),
            2,
        )
        self.assertIn("clear_account_scoped_session_data()", login_guard_code)


    def test_mobile_layout_and_reduced_motion_styles_are_present(self):
        self.assertIn("@media (max-width: 640px)", self.source)
        self.assertIn("@media (prefers-reduced-motion: reduce)", self.source)
        self.assertIn('[data-testid="stDataFrame"]', self.source)
        self.assertIn("overflow-wrap: anywhere", self.source)


    def test_core_research_workflow_stages_remain_in_navigation_order(self):
        stages = (
            "Research Planning Workspace",
            "Literature Review Matrix",
            "Research Gap Analyzer",
            "Research Methodology Builder",
            "Data Analysis & Results Workspace",
            "Results Interpretation & Report Generator",
            "Research Publication & Manuscript Builder",
        )
        positions = [
            self.source.index(f'"{stage}"')
            for stage in stages
        ]
        self.assertEqual(positions, sorted(positions))
        for stage in stages:
            with self.subTest(stage=stage):
                self.assertIn(stage, self.source)


    def test_core_research_stages_have_resolvable_page_routes(self):
        assignments = {
            node.targets[0].id: node.value
            for node in self.tree.body
            if isinstance(node, ast.Assign)
            and len(node.targets) == 1
            and isinstance(node.targets[0], ast.Name)
        }
        navigation = ast.literal_eval(assignments["NEUROLENS_NAVIGATION"])
        page_map = ast.literal_eval(assignments["NEUROLENS_PAGE_FUNCTIONS"])
        stages = (
            "Research Planning Workspace",
            "Literature Review Matrix",
            "Research Gap Analyzer",
            "Research Methodology Builder",
            "Data Analysis & Results Workspace",
            "Results Interpretation & Report Generator",
            "Research Publication & Manuscript Builder",
        )
        for stage in stages:
            with self.subTest(stage=stage):
                self.assertIn(stage, navigation)
                candidates = page_map[stage]
                self.assertTrue(candidates)
                self.assertTrue(
                    any(candidate in self.functions for candidate in candidates),
                    f"{stage} has no defined page function",
                )


    def test_research_workflow_stage_data_contracts_are_explicit(self):
        planning = ast.unparse(self.functions["page_research_planning_workspace"])
        literature = ast.unparse(self.functions["page_literature_review_matrix"])
        gap = ast.unparse(self.functions["page_research_gap_analyzer"])
        methodology = ast.unparse(self.functions["page_research_methodology_builder"])
        report = ast.unparse(self.functions["page_results_report_generator"])
        manuscript = ast.unparse(self.functions["page_manuscript_builder"])

        # Planning and methodology drafts have explicit session-local outputs.
        self.assertIn("st.session_state.rpw_plan", planning)
        self.assertIn("st.session_state.get('rpw_plan')", planning)
        self.assertIn("st.session_state.rmb_draft", methodology)
        self.assertIn("st.session_state.get('rmb_draft')", methodology)

        # Literature and gap review both use the same Research Library records.
        self.assertIn("st.session_state.get('research_results', [])", literature)
        self.assertIn("st.session_state.get('research_results', [])", gap)
        self.assertIn("st.session_state.rga_appraisals", gap)

        # Downstream writing stages expose the expected research sections.
        for field in ("rrg_question", "rrg_analysis", "rrg_results", "rrg_limitations"):
            with self.subTest(report_field=field):
                self.assertIn(field, report)
        for field in ("mb_title", "manuscript", "st.download_button"):
            with self.subTest(manuscript_field=field):
                self.assertIn(field, manuscript)


    def test_research_plan_can_be_imported_into_methodology_builder(self):
        code = ast.unparse(self.functions["page_research_methodology_builder"])
        self.assertIn("st.session_state.get('rpw_plan')", code)
        self.assertIn("rmb_import_plan", code)
        for target in (
            "rmb_topic", "rmb_question", "rmb_design",
            "rmb_rationale", "rmb_collection", "rmb_bias", "rmb_ethics",
        ):
            with self.subTest(target=target):
                self.assertIn(f"st.session_state['{target}']", code)
        self.assertIn("st.session_state.pop('rmb_draft', None)", code)
        self.assertIn("st.rerun()", code)


    def test_research_plan_import_validates_design_and_combines_rationale(self):
        code = ast.unparse(self.functions["page_research_methodology_builder"])
        self.assertIn("plan.get('design') in", code)
        self.assertIn("'Other / undecided'", code)
        for field in ("background", "gap", "aim"):
            with self.subTest(field=field):
                self.assertIn(f"plan.get('{field}', '')", code)
        self.assertIn("part for part in", code)
        self.assertIn("st.session_state.pop('rmb_draft', None)", code)
        self.assertIn("Planning draft imported.", code)


    def test_methodology_draft_can_be_imported_into_results_report(self):
        code = ast.unparse(self.functions["page_results_report_generator"])
        self.assertIn("st.session_state.get('rmb_draft')", code)
        self.assertIn("rrg_import_methodology", code)
        for target in (
            "rrg_title", "rrg_question", "rrg_design",
            "rrg_sample", "rrg_analysis", "rrg_limitations",
        ):
            with self.subTest(target=target):
                self.assertIn(f"st.session_state['{target}']", code)
        # Importing methods must not fabricate or retain old results/interpretations.
        for key in (
            "rrg_results", "rrg_interpretation", "rrg_comparison",
            "rrg_implications", "rrg_conclusion",
        ):
            with self.subTest(cleared=key):
                self.assertIn(f"st.session_state.pop('{key}', None)", code)
        self.assertIn("st.rerun()", code)


    def test_results_report_requires_verified_results_before_creating_draft(self):
        code = ast.unparse(self.functions["page_results_report_generator"])
        self.assertIn("required = [title.strip(), research_question.strip(), results.strip()]", code)
        self.assertIn("if not all(required)", code)
        self.assertIn("Title, research question and verified results are required", code)
        self.assertIn("st.session_state.rrg_report_draft", code)
        self.assertIn("results.strip()", code)
        self.assertIn("Verify all values, citations, statistical assumptions", code)


    def test_scientific_report_can_be_imported_into_manuscript_builder(self):
        report_code = ast.unparse(self.functions["page_results_report_generator"])
        manuscript_code = ast.unparse(self.functions["page_manuscript_builder"])
        cleanup_code = ast.unparse(self.functions["clear_account_scoped_session_data"])

        self.assertIn("st.session_state.rrg_report_draft", report_code)
        self.assertIn("'comparison': comparison.strip()", report_code)
        self.assertIn("'implications': implications.strip()", report_code)
        self.assertIn("methodology_detail_labels", report_code)
        self.assertIn("'methodology_details': methodology_details", report_code)
        for label, field in (
            ("Population and setting", "population"),
            ("Sampling and recruitment", "sampling"),
            ("Sample-size rationale", "sample"),
            ("Inclusion criteria", "inclusion"),
            ("Exclusion criteria", "exclusion"),
            ("Variables and definitions", "variables"),
            ("Measures and instruments", "measures"),
            ("Data-collection procedure", "collection"),
        ):
            with self.subTest(methodology_field=field):
                self.assertIn(f"('{label}', '{field}')", report_code)
        self.assertIn("report_draft.get('methodology_details')", manuscript_code)
        self.assertIn("Additional methodology details:", manuscript_code)
        self.assertIn("st.session_state.get('rrg_report_draft')", manuscript_code)
        self.assertIn("mb_import_report", manuscript_code)
        for target in (
            "mb_title", "mb_methods", "mb_results",
            "mb_discussion", "mb_conclusion", "mb_references",
        ):
            with self.subTest(target=target):
                self.assertIn(f"st.session_state['{target}']", manuscript_code)
        self.assertIn("st.session_state.pop('mb_abstract', None)", manuscript_code)
        self.assertIn("st.session_state['mb_introduction']", manuscript_code)
        self.assertIn("report_draft.get('question')", manuscript_code)
        self.assertIn("'rrg_report_draft'", cleanup_code)
        self.assertIn("st.rerun()", manuscript_code)

        self.assertIn("report_draft.get('comparison')", manuscript_code)
        self.assertIn("report_draft.get('implications')", manuscript_code)
        self.assertIn("mb_limitations", manuscript_code)
        self.assertIn("Limitations and alternative explanations", manuscript_code)
        self.assertIn("required_sections", manuscript_code)
        self.assertIn("missing_sections", manuscript_code)
        self.assertIn("Draft completeness check", manuscript_code)


    def test_manuscript_markdown_export_preserves_section_order_and_checklist(self):
        manuscript = ast.unparse(self.functions["page_manuscript_builder"])
        headings = (
            "## Abstract",
            "## 1. Introduction",
            "## 2. Methods",
            "## 3. Results",
            "## 4. Discussion",
            "### Limitations and alternative explanations",
            "## 5. Conclusion",
            "## Declarations",
            "## References",
            "## Supplementary materials",
            "## Submission checklist",
        )
        positions = [
            manuscript.index(heading)
            for heading in headings
        ]
        self.assertEqual(positions, sorted(positions))

        # Export remains UTF-8 Markdown and includes the user-selected checklist.
        self.assertIn("manuscript.encode('utf-8')", manuscript)
        self.assertIn("file_name='neurolens_manuscript_draft.md'", manuscript)
        self.assertIn("mime='text/markdown'", manuscript)
        self.assertIn("item in completed", manuscript)
        self.assertIn("for item in checks", manuscript)
        self.assertIn("Submission checklist", manuscript)
        self.assertIn("Draft not supplied.", manuscript)


    def test_manuscript_import_maps_report_content_without_dropping_sections(self):
        code = ast.unparse(self.functions["page_manuscript_builder"])
        expected_report_fields = (
            "title", "design", "sample", "methods", "question",
            "results", "interpretation", "comparison", "implications",
            "limitations", "conclusion", "references",
        )
        for field in expected_report_fields:
            with self.subTest(report_field=field):
                self.assertIn(f"report_draft.get('{field}'", code)

        # The import explicitly resets the abstract because the report has no
        # abstract field; it must not silently carry over an older manuscript.
        self.assertIn("st.session_state.pop('mb_abstract', None)", code)
        self.assertIn("st.session_state['mb_limitations']", code)
        self.assertIn("st.session_state['mb_references']", code)


    def test_manuscript_export_places_limitations_inside_discussion_before_conclusion(self):
        code = ast.unparse(self.functions["page_manuscript_builder"])
        discussion = code.index("## 4. Discussion")
        limitations = code.index("### Limitations and alternative explanations")
        conclusion = code.index("## 5. Conclusion")
        self.assertLess(discussion, limitations)
        self.assertLess(limitations, conclusion)
        self.assertIn("Limitations and alternative explanations (within Discussion)", code)


    def test_manuscript_builder_warns_when_submission_checklist_is_incomplete(self):
        code = ast.unparse(self.functions["page_manuscript_builder"])
        self.assertIn("pending_checks = len(checks) - len(completed)", code)
        self.assertIn("if pending_checks", code)
        self.assertIn("Submission checklist:", code)
        self.assertIn("still unchecked", code)
        self.assertIn("Complete or explicitly review each item before submission.", code)
        self.assertIn("all review items have been checked", code)
        # Checklist feedback is advisory; the draft remains downloadable.
        self.assertIn("st.download_button", code)


    def test_manuscript_builder_includes_methods_and_results_manual_review_guidance(self):
        code = ast.unparse(self.functions["page_manuscript_builder"])
        self.assertIn("Methods and Results content review", code)
        self.assertIn("manual review guide, not an automatic scientific validation", code)
        self.assertIn("study design, setting, population, sampling", code)
        self.assertIn("sample-size rationale, eligibility criteria, measures", code)
        self.assertIn("data-collection procedures and analysis methods", code)
        self.assertIn("participant or record flow, sample characteristics", code)
        self.assertIn("primary and secondary outcomes, missing data", code)
        self.assertIn("statistical estimates and uncertainty", code)


    def test_reference_manager_reports_missing_bibliographic_metadata(self):
        code = ast.unparse(self.functions["page_research_reference_citation_manager"])
        self.assertIn("Reference metadata quality review", code)
        self.assertIn("incomplete_records", code)
        self.assertIn("Authors", code)
        self.assertIn("Publication year", code)
        self.assertIn("Journal / publisher / website", code)
        self.assertIn("DOI or stable URL", code)
        self.assertIn("does not verify citation accuracy or DOI ownership", code)


    def test_reference_manager_detects_duplicate_doi_in_normalised_forms(self):
        code = ast.unparse(self.functions["page_research_reference_citation_manager"])
        self.assertIn("def _normalise_doi(value)", code)
        self.assertIn("doi_value.startswith(\'https://doi.org/\')", code)
        self.assertIn("doi_value.startswith(\'http://doi.org/\')", code)
        self.assertIn("duplicate_doi", code)
        self.assertIn("This DOI is already assigned to a saved reference", code)


    def test_reference_manager_supports_editing_and_revalidates_metadata(self):
        node = self.functions["page_research_reference_citation_manager"]
        code = ast.unparse(node)
        self.assertIn("edit_reference_form_", code)
        self.assertIn("Save reference changes", code)
        self.assertIn('st.session_state[state_key][original_index] = updated_record', code)
        self.assertIn("duplicate_edit_doi", code)
        self.assertIn("duplicate_edit_record", code)
        self.assertIn("updated_record['title']", code)
        self.assertIn("updated_record['url']", code)
        self.assertIn("def _normalise_doi(value)", code)
        self.assertIn("st.rerun()", code)


    def test_reference_manager_escapes_bibtex_special_characters(self):
        node = self.functions["page_research_reference_citation_manager"]
        code = ast.unparse(node)
        self.assertIn("def _bibtex_escape(value)", code)
        self.assertIn("replacements.get(char, char)", code)
        self.assertIn("_bibtex_escape(item.get('title', ''))", code)
        self.assertIn("_bibtex_escape(item.get('authors', ''))", code)
        self.assertIn("_bibtex_escape(item.get('doi', ''))", code)
        self.assertIn("reference_manager_bib", code)
        escape_function = next(
            item for item in ast.walk(node)
            if isinstance(item, ast.FunctionDef) and item.name == "_bibtex_escape"
        )
        escape_mapping = next(item for item in ast.walk(escape_function) if isinstance(item, ast.Dict))
        replacements = {
            ast.literal_eval(key): ast.literal_eval(value)
            for key, value in zip(escape_mapping.keys, escape_mapping.values)
        }
        self.assertEqual(replacements["&"], r"\&")
        self.assertEqual(replacements["%"], r"\%")
        self.assertEqual(replacements["_"], r"\_")
        self.assertEqual(replacements["\\"], r"\textbackslash{}")


    def test_reference_manager_accepts_http_and_https_doi_resolvers(self):
        node = self.functions["page_research_reference_citation_manager"]
        code = ast.unparse(node)
        self.assertIn("https://doi.org/", code)
        self.assertIn("http://doi.org/", code)
        self.assertIn("http(s)://doi.org/ link", code)


    def test_apa_reference_formatter_canonicalizes_doi_resolver_links(self):
        manager_node = self.functions["page_research_reference_citation_manager"]
        node = next(
            item for item in ast.walk(manager_node)
            if isinstance(item, ast.FunctionDef) and item.name == "_reference_apa_text"
        )
        code = ast.unparse(node)
        self.assertIn("https://doi.org/", code)
        self.assertIn("http://doi.org/", code)
        self.assertIn("doi_value.rstrip(' .;,')", code)
        self.assertIn("text_line += f' {doi_value}'", code)

        isolated = ast.fix_missing_locations(ast.Module(body=[node], type_ignores=[]))
        namespace = {}
        exec(compile(isolated, "<apa_reference_formatter>", "exec"), namespace)
        formatter = namespace["_reference_apa_text"]
        base = {"authors": "A. Author", "year": "2024", "title": "A study"}

        for supplied_doi in (
            "10.1234/example.",
            "https://doi.org/10.1234/example.",
            "http://doi.org/10.1234/example;",
        ):
            with self.subTest(doi=supplied_doi):
                result = formatter({**base, "doi": supplied_doi})
                self.assertTrue(result.endswith("https://doi.org/10.1234/example"))
                self.assertNotIn("http://doi.org/", result)


    def test_bibtex_escape_function_produces_valid_latex_escapes(self):
        manager_node = self.functions["page_research_reference_citation_manager"]
        node = next(
            item for item in ast.walk(manager_node)
            if isinstance(item, ast.FunctionDef) and item.name == "_bibtex_escape"
        )
        isolated = ast.fix_missing_locations(ast.Module(body=[node], type_ignores=[]))
        namespace = {}
        exec(compile(isolated, "<bibtex_escape>", "exec"), namespace)
        escape = namespace["_bibtex_escape"]

        cases = {
            r"100%_safe & sound": r"100\%\_safe \& sound",
            r"Cost $5 #1": r"Cost \$5 \#1",
            r"{nested}": r"\{nested\}",
            r"A\B": r"A\textbackslash{}B",
            "": "",
        }
        for supplied, expected in cases.items():
            with self.subTest(value=supplied):
                self.assertEqual(escape(supplied), expected)
        self.assertEqual(escape(None), "")
        self.assertEqual(escape(2026), "2026")


    def test_reference_manager_normalises_doi_for_duplicate_detection(self):
        manager_node = self.functions["page_research_reference_citation_manager"]
        node = next(
            item for item in ast.walk(manager_node)
            if isinstance(item, ast.FunctionDef) and item.name == "_normalise_doi"
        )
        isolated = ast.fix_missing_locations(ast.Module(body=[node], type_ignores=[]))
        namespace = {}
        exec(compile(isolated, "<normalise_doi>", "exec"), namespace)
        normalise = namespace["_normalise_doi"]

        expected = "10.1234/example"
        variants = (
            "10.1234/example",
            "10.1234/example.",
            "https://doi.org/10.1234/example",
            "http://doi.org/10.1234/example;",
            " HTTPS://DOI.ORG/10.1234/example, ",
        )
        for supplied in variants:
            with self.subTest(doi=supplied):
                self.assertEqual(normalise(supplied), expected)
        self.assertEqual(normalise(None), "")


    def test_methodology_builder_reports_missing_sections_and_accepts_completed_draft(self):
        manager_node = self.functions["page_research_methodology_builder"]
        node = next(
            item for item in ast.walk(manager_node)
            if isinstance(item, ast.FunctionDef) and item.name == "_missing_methodology_sections"
        )
        isolated = ast.fix_missing_locations(ast.Module(body=[node], type_ignores=[]))
        namespace = {}
        exec(compile(isolated, "<methodology_completeness>", "exec"), namespace)
        check = namespace["_missing_methodology_sections"]

        incomplete = {
            "rationale": " ", "population": "Adults in community settings",
            "sampling": "", "sample": "Power analysis planned",
            "inclusion": "Adults 18+", "exclusion": "",
            "objective_variable_map": "Objective 1 maps to exposure and outcome",
            "variables": "Exposure and outcome defined",
            "measures": "Validated scale to be selected",
            "collection": " ", "analysis": "Regression model",
            "bias": "Confounding considered", "ethics": "Consent and privacy plan",
        }
        self.assertEqual(
            check(incomplete),
            [
                "Design rationale",
                "Sampling and recruitment",
                "Exclusion criteria",
                "Data collection and timeline",
            ],
        )
        complete = {key: "Provided" for key in incomplete}
        self.assertEqual(check(complete), [])
        self.assertEqual(check({}), [
            "Design rationale", "Target population and setting",
            "Sampling and recruitment", "Sample-size rationale",
            "Inclusion criteria", "Exclusion criteria",
            "Objective-to-variable mapping", "Variables and operational definitions",
            "Measures and validation evidence",
            "Data collection and timeline", "Analysis plan",
            "Bias and mitigation", "Ethics and data protection",
        ])


    def test_methodology_objectives_and_hypotheses_are_design_aware(self):
        manager_node = self.functions["page_research_methodology_builder"]
        node = next(
            item for item in ast.walk(manager_node)
            if isinstance(item, ast.FunctionDef) and item.name == "_missing_question_components"
        )
        isolated = ast.fix_missing_locations(ast.Module(body=[node], type_ignores=[]))
        namespace = {}
        exec(compile(isolated, "<methodology_question_components>", "exec"), namespace)
        check = namespace["_missing_question_components"]

        self.assertEqual(
            check({"design": "Qualitative", "objectives": "", "hypotheses": ""}),
            ["Research objectives"],
        )
        self.assertEqual(
            check({
                "design": "Cross-sectional observational",
                "objectives": "Estimate association",
                "hypotheses": "",
            }),
            ["Hypotheses (consider whether a formal hypothesis is appropriate)"],
        )
        self.assertEqual(
            check({
                "design": "Qualitative",
                "objectives": "Explore lived experiences",
                "hypotheses": "",
            }),
            [],
        )


    def test_literature_matrix_includes_researcher_authored_synthesis(self):
        code = ast.unparse(self.functions["page_literature_review_matrix"])
        for field in (
            "Cross-study evidence synthesis",
            "Overall pattern across findings",
            "Differences in populations, settings, measures or study designs",
            "Evidence limitations and under-represented populations or contexts",
            "Provisional synthesis and what still needs verification",
            "lrm_synthesis_consistency",
            "lrm_synthesis_heterogeneity",
            "lrm_synthesis_gaps",
            "lrm_synthesis_conclusion",
        ):
            self.assertIn(field, code)
        self.assertIn("synthesis_consistency", code)
        self.assertIn("synthesis_conclusion", code)

    def test_research_gap_analyzer_links_methodology_draft(self):
        code = ast.unparse(self.functions["page_research_gap_analyzer"])
        self.assertIn("rmb_draft", code)
        self.assertIn("research_plan.get", code)
        self.assertIn("plan_objectives", code)
        self.assertIn("value=plan_question", code)
        self.assertIn("value=plan_objectives", code)
        self.assertIn("methodology_topic", code)
        self.assertIn("**Methodology topic:**", code)

    def test_literature_matrix_records_cross_study_comparisons(self):
        code = ast.unparse(self.functions["page_literature_review_matrix"])
        for field in (
            "Relationship to findings in other reviewed studies",
            "Broadly consistent",
            "Partially consistent",
            "Conflicting",
            "Not directly comparable",
            "Cross-study comparison note",
            "evidence_pattern",
            "comparison_note",
        ):
            self.assertIn(field, code)
        self.assertIn("evidence_pattern", code)
        self.assertIn("comparison_note", code)

    def test_research_gap_analyzer_captures_evidence_traceability(self):
        code = ast.unparse(self.functions["page_research_gap_analyzer"])
        for field in (
            "Evidence source identifier",
            "Proposed research-gap statement",
            "Research question this evidence informs",
            "Research objective linked to this evidence",
            "Role of this source in the gap argument",
            "source_identifier",
            "gap_statement",
            "linked_question",
            "linked_objective",
            "evidence_role",
        ):
            self.assertIn(field, code)
        self.assertIn("item.get('source_identifier')", code)
        self.assertIn("item.get('gap_statement')", code)
        self.assertIn("item.get('linked_question')", code)
        self.assertIn("item.get('linked_objective')", code)

    def test_methodology_protocol_alignment_warnings(self):
        manager_node = self.functions["page_research_methodology_builder"]
        node = next(
            item for item in ast.walk(manager_node)
            if isinstance(item, ast.FunctionDef) and item.name == "_protocol_alignment_warnings"
        )
        isolated = ast.fix_missing_locations(ast.Module(body=[node], type_ignores=[]))
        namespace = {}
        exec(compile(isolated, "<protocol_alignment>", "exec"), namespace)
        check = namespace["_protocol_alignment_warnings"]

        warnings = check({"design": "Randomised / controlled experiment"})
        self.assertTrue(any("research question" in item.lower() for item in warnings))
        self.assertTrue(any("primary outcome" in item.lower() for item in warnings))
        self.assertTrue(any("analysis" in item.lower() for item in warnings))
        self.assertTrue(any("sampling" in item.lower() for item in warnings))

        complete_quantitative = {
            "design": "Cohort study",
            "question": "Is exposure associated with outcome?",
            "objectives": "Estimate the association.",
            "objective_variable_map": "Objective 1 -> exposure and primary outcome.",
            "primary_outcome": "Incident outcome at 12 months.",
            "analysis": "Adjusted regression model.",
            "independent_variables": "Baseline exposure.",
            "sampling": "Recruit eligible participants from defined clinics.",
        }
        self.assertEqual(check(complete_quantitative), [])

        qualitative = check({
            "design": "Qualitative",
            "question": "How do participants describe access?",
            "objectives": "Explore experiences.",
            "objective_variable_map": "Objective 1 -> interview accounts.",
            "analysis": "Reflexive thematic analysis.",
            "qualitative_quality_plan": "Pilot guide and maintain reflexive notes.",
            "sampling": "Purposive recruitment.",
        })
        self.assertEqual(qualitative, [])

    def test_methodology_ethics_and_data_governance_warnings(self):
        manager_node = self.functions["page_research_methodology_builder"]
        node = next(
            item for item in ast.walk(manager_node)
            if isinstance(item, ast.FunctionDef) and item.name == "_ethics_data_governance_warnings"
        )
        isolated = ast.fix_missing_locations(ast.Module(body=[node], type_ignores=[]))
        namespace = {}
        exec(compile(isolated, "<ethics_data_governance>", "exec"), namespace)
        check = namespace["_ethics_data_governance_warnings"]

        warnings = check({"design": "Cohort study"})
        self.assertEqual(len(warnings), 6)
        self.assertTrue(any("ethics review body" in item for item in warnings))
        self.assertTrue(any("consent process" in item for item in warnings))
        self.assertTrue(any("participant risks" in item for item in warnings))
        self.assertTrue(any("data-retention period" in item for item in warnings))
        self.assertEqual(check({
            "design": "Cohort study",
            "ethics_approval_plan": "Submitted to institutional ethics committee; approval pending.",
            "consent_plan": "Written informed consent; voluntary withdrawal without penalty.",
            "risk_safeguarding_plan": "Minimal risk; distress protocol and referral pathway.",
            "privacy_security_plan": "Collect minimum data; pseudonymise; role-based access; encrypted storage.",
            "retention_deletion_plan": "Retain for five years under institutional policy, then securely delete.",
            "vulnerable_groups_plan": "Adults with capacity only; additional protections documented if eligibility changes.",
        }), [])
        self.assertEqual(len(check({
            "design": "Systematic review",
            "privacy_security_plan": "Public literature only.",
            "retention_deletion_plan": "Store screening log under project policy.",
            "vulnerable_groups_plan": "No direct participant contact; not applicable.",
        })), 0)

    def test_methodology_measurement_quality_warnings(self):
        manager_node = self.functions["page_research_methodology_builder"]
        node = next(
            item for item in ast.walk(manager_node)
            if isinstance(item, ast.FunctionDef) and item.name == "_measurement_quality_warnings"
        )
        isolated = ast.fix_missing_locations(ast.Module(body=[node], type_ignores=[]))
        namespace = {}
        exec(compile(isolated, "<measurement_quality>", "exec"), namespace)
        check = namespace["_measurement_quality_warnings"]

        self.assertEqual(len(check({"design": "Cross-sectional observational"})), 4)
        self.assertEqual(len(check({"design": "Qualitative"})), 3)
        self.assertEqual(check({
            "design": "Cross-sectional observational",
            "instrument_details": "Validated questionnaire; scoring manual; baseline.",
            "validity_evidence": "Content and construct validity evidence in target-language population.",
            "reliability_evidence": "Published test-retest reliability in comparable population.",
            "adaptation_pilot_plan": "No translation needed; pilot tested for comprehension.",
        }), [])
        self.assertEqual(check({
            "design": "Qualitative",
            "instrument_details": "Semi-structured interview guide and recording protocol.",
            "qualitative_quality_plan": "Peer debriefing, reflexive notes and audit trail.",
            "adaptation_pilot_plan": "Guide piloted with two volunteers; revisions documented.",
        }), [])

    def test_methodology_missing_data_attrition_warnings(self):
        manager_node = self.functions["page_research_methodology_builder"]
        node = next(
            item for item in ast.walk(manager_node)
            if isinstance(item, ast.FunctionDef) and item.name == "_missing_data_attrition_warnings"
        )
        isolated = ast.fix_missing_locations(ast.Module(body=[node], type_ignores=[]))
        namespace = {}
        exec(compile(isolated, "<missing_data_attrition>", "exec"), namespace)
        check = namespace["_missing_data_attrition_warnings"]

        self.assertEqual(check({"design": "Qualitative"}), [])
        warnings = check({"design": "Cohort study"})
        self.assertEqual(len(warnings), 3)
        self.assertTrue(any("missing values" in item for item in warnings))
        self.assertTrue(any("withdrawals" in item for item in warnings))
        self.assertTrue(any("retention" in item for item in warnings))
        self.assertEqual(check({
            "design": "Longitudinal observational",
            "missing_data_plan": "Describe missingness patterns and use multiple imputation if justified; sensitivity analysis planned.",
            "attrition_plan": "Record withdrawal date and reason; report participant flow.",
            "retention_plan": "Offer reminder preferences and allow withdrawal without penalty.",
        }), [])
        self.assertEqual(check({
            "design": "Cross-sectional observational",
            "missing_data_plan": "Describe missingness and sensitivity analysis.",
            "attrition_plan": "Report incomplete responses and reasons.",
        }), [])

    def test_methodology_sample_size_planning_warnings(self):
        manager_node = self.functions["page_research_methodology_builder"]
        node = next(
            item for item in ast.walk(manager_node)
            if isinstance(item, ast.FunctionDef) and item.name == "_sample_size_planning_warnings"
        )
        isolated = ast.fix_missing_locations(ast.Module(body=[node], type_ignores=[]))
        namespace = {}
        exec(compile(isolated, "<sample_size_planning>", "exec"), namespace)
        check = namespace["_sample_size_planning_warnings"]

        self.assertEqual(check({"design": "Qualitative"}), [])
        warnings = check({"design": "Cohort study"})
        self.assertEqual(len(warnings), 2)
        self.assertTrue(any("sample-size target" in item for item in warnings))
        self.assertTrue(any("effect size" in item for item in warnings))
        self.assertEqual(check({
            "design": "Randomised / controlled experiment",
            "sample_size_target": "120",
            "power_assumptions": "Power 80%, alpha 0.05, effect size 0.3, allow 15% attrition",
        }), [])
        unclear = check({
            "design": "Cross-sectional observational",
            "sample_size_target": "200",
            "power_assumptions": "Conveniently selected",
        })
        self.assertTrue(any("Clarify" in item for item in unclear))

    def test_methodology_outcome_analysis_intent_warnings(self):
        manager_node = self.functions["page_research_methodology_builder"]
        node = next(
            item for item in ast.walk(manager_node)
            if isinstance(item, ast.FunctionDef) and item.name == "_outcome_analysis_intent_warnings"
        )
        isolated = ast.fix_missing_locations(ast.Module(body=[node], type_ignores=[]))
        namespace = {}
        exec(compile(isolated, "<outcome_analysis_intent>", "exec"), namespace)
        check = namespace["_outcome_analysis_intent_warnings"]

        self.assertEqual(check({"design": "Qualitative"}), [])
        warnings = check({"design": "Cohort study"})
        self.assertEqual(len(warnings), 2)
        self.assertTrue(any("primary outcome" in item for item in warnings))
        self.assertTrue(any("Classify" in item for item in warnings))
        self.assertEqual(check({
            "design": "Randomised / controlled experiment",
            "primary_outcome": "Memory score at 4 weeks",
            "secondary_outcomes": "Attention score",
            "analysis_intent": "Confirmatory",
            "hypotheses": "Intervention improves memory",
        }), [])
        both = check({
            "design": "Cohort study",
            "primary_outcome": "Incident diagnosis",
            "analysis_intent": "Both",
            "analysis": "Regression with sensitivity checks",
        })
        self.assertTrue(any("Separate" in item for item in both))
        no_hypothesis = check({
            "design": "Cross-sectional observational",
            "primary_outcome": "Attention score",
            "analysis_intent": "Confirmatory",
        })
        self.assertTrue(any("pre-specified hypothesis" in item for item in no_hypothesis))

    def test_methodology_analysis_plan_consistency_warnings(self):
        manager_node = self.functions["page_research_methodology_builder"]
        node = next(
            item for item in ast.walk(manager_node)
            if isinstance(item, ast.FunctionDef) and item.name == "_analysis_plan_consistency_warnings"
        )
        isolated = ast.fix_missing_locations(ast.Module(body=[node], type_ignores=[]))
        namespace = {}
        exec(compile(isolated, "<analysis_plan_consistency>", "exec"), namespace)
        check = namespace["_analysis_plan_consistency_warnings"]

        self.assertEqual(check({
            "design": "Qualitative", "analysis": "Thematic analysis with iterative coding",
        }), [])
        self.assertTrue(check({
            "design": "Qualitative", "analysis": "Regression and correlation analysis",
        }))
        self.assertTrue(check({
            "design": "Cohort study", "analysis": "Thematic analysis and coding",
        }))
        self.assertTrue(check({
            "design": "Mixed methods", "analysis": "Thematic analysis",
        }))
        self.assertEqual(check({
            "design": "Mixed methods",
            "analysis": "Thematic analysis and regression statistics",
        }), [])
        self.assertEqual(check({"design": "Qualitative", "analysis": ""}), [])

    def test_methodology_builder_requires_explicit_objective_variable_mapping(self):
        manager_node = self.functions["page_research_methodology_builder"]
        node = next(
            item for item in ast.walk(manager_node)
            if isinstance(item, ast.FunctionDef) and item.name == "_missing_methodology_sections"
        )
        isolated = ast.fix_missing_locations(ast.Module(body=[node], type_ignores=[]))
        namespace = {}
        exec(compile(isolated, "<methodology_mapping>", "exec"), namespace)
        check = namespace["_missing_methodology_sections"]
        draft = {
            "rationale": "Design rationale", "population": "Adults",
            "sampling": "Purposive sampling", "sample": "Rationale documented",
            "inclusion": "Adults", "exclusion": "Under 18",
            "variables": "Exposure and outcome", "measures": "Validated measure",
            "collection": "Interview", "analysis": "Thematic analysis",
            "bias": "Reflexivity", "ethics": "Consent and privacy",
        }
        self.assertEqual(check(draft), ["Objective-to-variable mapping"])
        draft["objective_variable_map"] = "Objective 1 -> lived experience construct"
        self.assertEqual(check(draft), [])


    def test_research_gap_analyzer_links_cross_study_synthesis(self):
        code = ast.unparse(self.functions["page_research_gap_analyzer"])
        for field in (
            "Cross-study synthesis available from Literature Review Matrix",
            "lrm_synthesis_consistency",
            "lrm_synthesis_heterogeneity",
            "lrm_synthesis_gaps",
            "lrm_synthesis_conclusion",
            "Cross-study synthesis relevant to this proposed gap",
            "linked_synthesis",
        ):
            self.assertIn(field, code)
        self.assertIn("linked_synthesis.strip()", code)
        self.assertIn("linked_synthesis", code)
        self.assertIn("item.get(", code)
        self.assertIn("linked_synthesis", code)



    def test_reference_manager_formats_records_and_rejects_duplicates(self):
        node = self.functions["_build_reference_manager_markdown"]
        module = ast.Module(body=[node], type_ignores=[])
        namespace = {}
        exec(compile(module, "<reference_manager>", "exec"), namespace)
        build = namespace["_build_reference_manager_markdown"]
        valid = (
            "Smith AB; 2024; Example study; Journal One; https://doi.org/10.1/a"
            + chr(10)
            + "Jones CD; 2023; Another study; Journal Two; PMID:12345"
        )
        rendered, error = build(valid)
        self.assertEqual(error, "")
        self.assertIn("Smith AB (2024). Example study.", rendered)
        self.assertIn("Jones CD (2023). Another study.", rendered)
        duplicate, duplicate_error = build(
            "Smith AB; 2024; First; Journal; https://doi.org/10.1/a"
            + chr(10)
            + "Jones CD; 2023; Second; Journal; https://doi.org/10.1/a/"
        )
        self.assertEqual(duplicate, "")
        self.assertIn("Duplicate source identifier", duplicate_error)
        malformed, malformed_error = build("Smith AB; 2024; Missing fields")
        self.assertEqual(malformed, "")
        self.assertIn("exactly five non-empty fields", malformed_error)

    def test_manuscript_builder_exports_structured_reference_register(self):
        code = ast.unparse(self.functions["page_manuscript_builder"])
        self.assertIn("_build_reference_manager_markdown(reference_entries)", code)
        self.assertIn("mb_reference_entries", code)
        self.assertIn("Structured reference records", code)
        cleanup = ast.unparse(self.functions["clear_account_scoped_session_data"])
        self.assertIn("mb_reference_entries", cleanup)



    def test_citation_audit_matches_and_flags_unmatched_identifiers(self):
        nodes = [
            self.functions["_normalise_reference_identifier"],
            self.functions["_audit_manuscript_citations"],
        ]
        module = ast.Module(body=nodes, type_ignores=[])
        namespace = {"re": __import__("re")}
        exec(compile(module, "<citation_audit>", "exec"), namespace)
        audit = namespace["_audit_manuscript_citations"]
        refs = (
            "Smith AB; 2024; Example study; Journal One; https://doi.org/10.1/a"
            + chr(10)
            + "Jones CD; 2023; Another study; Journal Two; PMID:12345"
        )
        report, unmatched, uncited = audit(
            refs,
            "https://doi.org/10.1/a/"
            + chr(10)
            + "https://doi.org/10.1/missing",
        )
        self.assertIn("Matched in-text identifiers", report)
        self.assertEqual(unmatched, ["https://doi.org/10.1/missing"])
        self.assertEqual(uncited, ["pmid:12345"])
        self.assertIn("does not parse citation styles", report)

    def test_manuscript_exports_citation_cross_check_and_clears_input(self):
        code = ast.unparse(self.functions["page_manuscript_builder"])
        self.assertIn("_audit_manuscript_citations", code)
        self.assertIn("Citation cross-check", code)
        cleanup = ast.unparse(self.functions["clear_account_scoped_session_data"])
        self.assertIn("mb_in_text_identifiers", cleanup)


    def test_reference_completeness_audit_flags_missing_fields_and_bad_identifiers(self):
        node = self.functions["_audit_reference_completeness"]
        module = ast.Module(body=[node], type_ignores=[])
        namespace = {}
        exec(compile(module, "<reference_completeness>", "exec"), namespace)
        audit = namespace["_audit_reference_completeness"]
        entries = (
            "Smith AB; 2024; Complete; Journal; https://doi.org/10.1/example"
            + chr(10)
            + "Jones CD; 20X3; Incomplete year; Journal; bad-id"
            + chr(10)
            + "Missing fields; 2022; Short"
        )
        report, incomplete, invalid = audit(entries)
        self.assertEqual(incomplete, [2, 3])
        self.assertEqual(invalid, [2])
        self.assertIn("does not retrieve or verify", report)

    def test_reference_style_formatter_supports_simplified_apa_and_vancouver(self):
        node = self.functions["_format_reference_style"]
        module = ast.Module(body=[node], type_ignores=[])
        display_node = self.functions["_display_reference_identifier"]
        normalise_node = self.functions["_normalise_reference_identifier"]
        module = ast.Module(body=[normalise_node, display_node, node], type_ignores=[])
        namespace = {"re": re}
        exec(compile(module, "<reference_style>", "exec"), namespace)
        format_refs = namespace["_format_reference_style"]
        entry = "Smith AB; 2024; Example title; Journal One; PMID:12345"
        apa, error = format_refs(entry, "APA-like")
        self.assertEqual(error, "")
        self.assertIn("Smith AB (2024). Example title.", apa)
        vancouver, error = format_refs(entry, "Vancouver-like")
        self.assertEqual(error, "")
        self.assertTrue(vancouver.startswith("1. Smith AB. Example title."))
        malformed, error = format_refs("Smith; 2024; Missing", "APA-like")
        self.assertEqual(malformed, "")
        self.assertIn("incomplete", error)

    def test_manuscript_builder_exposes_reference_audit_and_style_selection(self):
        code = ast.unparse(self.functions["page_manuscript_builder"])
        self.assertIn("_audit_reference_completeness(reference_entries)", code)
        self.assertIn("_format_reference_style(reference_entries, reference_style)", code)
        self.assertIn("mb_reference_style", code)
        self.assertIn("Formatted reference preview", code)


    def test_crossref_lookup_rejects_non_doi_without_network_access(self):
        node = self.functions["_fetch_crossref_metadata"]
        module = ast.Module(body=[node], type_ignores=[])
        namespace = {"re": __import__("re"), "Request": object, "urlopen": None, "json": __import__("json")}
        exec(compile(module, "<crossref_lookup>", "exec"), namespace)
        result = namespace["_fetch_crossref_metadata"]("not-a-doi")
        self.assertIn("error", result)
        self.assertIn("10.xxxx/xxxxx", result["error"])

    def test_crossref_lookup_parses_deposited_metadata_without_overwriting_records(self):
        import json
        import re

        node = self.functions["_fetch_crossref_metadata"]
        module = ast.Module(body=[node], type_ignores=[])
        captured = {}

        class FakeResponse:
            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

            def read(self):
                return json.dumps({"message": {
                    "title": ["A cognitive study"],
                    "author": [{"given": "A.", "family": "Smith"}],
                    "published-print": {"date-parts": [[2024, 3, 1]]},
                    "container-title": ["Journal of Example Studies"],
                    "DOI": "10.1234/example",
                    "type": "journal-article",
                    "publisher": "Example Press",
                    "URL": "https://doi.org/10.1234/example",
                }}).encode("utf-8")

        def fake_request(url, headers):
            captured["url"] = url
            captured["headers"] = headers
            return object()

        namespace = {
            "re": re,
            "json": json,
            "Request": fake_request,
            "urlopen": lambda request, timeout: FakeResponse(),
        }
        exec(compile(module, "<crossref_lookup>", "exec"), namespace)
        result = namespace["_fetch_crossref_metadata"]("https://doi.org/10.1234/example")
        self.assertEqual(result["title"], "A cognitive study")
        self.assertEqual(result["authors"], "A. Smith")
        self.assertEqual(result["year"], "2024")
        self.assertEqual(result["journal_or_source"], "Journal of Example Studies")
        self.assertIn("10.1234%2Fexample", captured["url"])
        self.assertEqual(captured["headers"]["Accept"], "application/json")
        self.assertIn("verify against the publisher", result["source"])

    def test_crossref_lookup_normalizes_doi_urls_and_exposes_metadata_preview(self):
        node = self.functions["_fetch_crossref_metadata"]
        code = ast.unparse(node)
        self.assertIn("quote(value, safe='')", code)
        self.assertIn("Crossref-deposited metadata", code)
        self.assertIn("publisher record", code)
        self.assertIn("urlopen(request, timeout=8)", code)
        page = ast.unparse(self.functions["page_manuscript_builder"])
        self.assertIn("_fetch_crossref_metadata(crossref_doi)", page)
        cleanup = ast.unparse(self.functions["clear_account_scoped_session_data"])
        self.assertIn("mb_crossref_metadata", cleanup)
        self.assertIn("mb_crossref_doi", cleanup)


    def test_pubmed_lookup_rejects_non_numeric_pmid_without_network(self):
        node = self.functions["_fetch_pubmed_metadata"]
        module = ast.Module(body=[node], type_ignores=[])
        namespace = {"re": __import__("re"), "Request": object, "urlopen": None, "json": __import__("json")}
        exec(compile(module, "<pubmed_lookup>", "exec"), namespace)
        result = namespace["_fetch_pubmed_metadata"]("PMID:abc")
        self.assertIn("error", result)
        self.assertIn("numeric PMID", result["error"])

    def test_pubmed_lookup_parses_summary_response(self):
        import json
        import re

        node = self.functions["_fetch_pubmed_metadata"]
        module = ast.Module(body=[node], type_ignores=[])
        captured = {}

        class FakeResponse:
            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

            def read(self):
                return json.dumps({"result": {
                    "12345678": {
                        "title": "A study of attention",
                        "authors": [{"name": "A. Smith"}, {"name": "B. Jones"}],
                        "pubdate": "2024 Mar",
                        "fulljournalname": "Journal of Cognitive Studies",
                        "source": "J Cogn Stud",
                        "elocationid": "doi: 10.1234/example",
                        "volume": "12",
                        "issue": "3",
                        "pages": "10-18",
                        "pubtype": ["Journal Article"],
                    }
                }}).encode("utf-8")

        def fake_request(url, headers):
            captured["url"] = url
            captured["headers"] = headers
            return object()

        namespace = {
            "re": re,
            "json": json,
            "Request": fake_request,
            "urlopen": lambda request, timeout: FakeResponse(),
        }
        exec(compile(module, "<pubmed_lookup>", "exec"), namespace)
        result = namespace["_fetch_pubmed_metadata"]("PMID:12345678")
        self.assertEqual(result["title"], "A study of attention")
        self.assertEqual(result["authors"], "A. Smith; B. Jones")
        self.assertEqual(result["year"], "2024")
        self.assertEqual(result["PMID"], "12345678")
        self.assertIn("id=12345678", captured["url"])
        self.assertIn("verify against the publisher", result["source"])

    def test_manuscript_builder_exposes_pubmed_lookup_and_account_cleanup(self):
        code = ast.unparse(self.functions["page_manuscript_builder"])
        self.assertIn("_fetch_pubmed_metadata(pubmed_pmid)", code)
        self.assertIn("Fetch PubMed metadata", code)
        cleanup = ast.unparse(self.functions["clear_account_scoped_session_data"])
        self.assertIn("mb_pubmed_metadata", cleanup)
        self.assertIn("mb_pubmed_pmid", cleanup)


    def test_metadata_reference_builder_sanitizes_fields_and_requires_complete_data(self):
        node = self.functions["_build_reference_entry_from_metadata"]
        module = ast.Module(body=[node], type_ignores=[])
        namespace = {"re": __import__("re")}
        exec(compile(module, "<reference_entry>", "exec"), namespace)
        build = namespace["_build_reference_entry_from_metadata"]
        metadata = {
            "authors": "Smith AB; Jones CD",
            "year": "2024",
            "title": "A study\nwith line break",
            "journal_or_source": "Journal One",
        }
        entry, error = build(metadata, "PMID:12345")
        self.assertEqual(error, "")
        self.assertEqual(entry, "Smith AB Jones CD; 2024; A study with line break; Journal One; PMID:12345")
        incomplete, error = build({"authors": "Smith"}, "PMID:12345")
        self.assertEqual(incomplete, "")
        self.assertIn("missing", error)

    def test_reference_import_appends_once_with_real_newline(self):
        nodes = [
            self.functions["_normalise_reference_identifier"],
            self.functions["_append_reference_entry"],
        ]
        module = ast.Module(body=nodes, type_ignores=[])
        namespace = {"re": __import__("re")}
        exec(compile(module, "<append_reference>", "exec"), namespace)
        append = namespace["_append_reference_entry"]
        entry1 = "Smith AB; 2024; Study One; Journal One; PMID:12345"
        entry2 = "Jones CD; 2023; Study Two; Journal Two; DOI:10.1234/example"
        result, error = append("", entry1)
        self.assertEqual(error, "")
        result, error = append(result, entry2)
        self.assertEqual(error, "")
        self.assertEqual(result.splitlines(), [entry1, entry2])
        unchanged, error = append(result, entry1)
        self.assertEqual(unchanged, result)
        self.assertIn("already", error)

    def test_reference_import_normalizes_doi_urls_prefixes_and_pmid_labels(self):
        nodes = [
            self.functions["_normalise_reference_identifier"],
            self.functions["_append_reference_entry"],
        ]
        module = ast.Module(body=nodes, type_ignores=[])
        namespace = {"re": __import__("re")}
        exec(compile(module, "<canonical_reference>", "exec"), namespace)
        append = namespace["_append_reference_entry"]
        existing = "Smith AB; 2024; Study One; Journal One; https://doi.org/10.1234/ABC."
        for duplicate in [
            "Jones CD; 2023; Study Two; Journal Two; DOI:10.1234/abc",
            "Jones CD; 2023; Study Two; Journal Two; http://dx.doi.org/10.1234/ABC",
        ]:
            unchanged, error = append(existing, duplicate)
            self.assertEqual(unchanged, existing)
            self.assertIn("already", error)
        pmid_existing = "Smith AB; 2024; Study One; Journal One; PMID:12345"
        unchanged, error = append(pmid_existing, "Jones CD; 2023; Study Two; Journal Two; pmid: 12345")
        self.assertEqual(unchanged, pmid_existing)
        self.assertIn("already", error)

    def test_bibliography_quality_flags_normalized_duplicates_and_url_only_ids(self):
        nodes = [
            self.functions["_normalise_reference_identifier"],
            self.functions["_audit_reference_quality"],
        ]
        module = ast.Module(body=nodes, type_ignores=[])
        namespace = {"re": __import__("re")}
        exec(compile(module, "<bibliography_quality>", "exec"), namespace)
        audit = namespace["_audit_reference_quality"]
        report, duplicates, missing_ids = audit("\n".join([
            "Smith AB; 2024; Study One; Journal One; https://doi.org/10.1234/ABC",
            "Jones CD; 2023; Study Two; Journal Two; DOI:10.1234/abc",
            "Lee EF; 2022; Study Three; Journal Three; https://publisher.example/article",
        ]))
        self.assertEqual(duplicates, [(1, 2)])
        self.assertEqual(missing_ids, [3])
        self.assertIn("1/2", report)
        self.assertIn("3", report)

    def test_manuscript_builder_offers_reviewed_metadata_import_for_both_sources(self):
        code = ast.unparse(self.functions["page_manuscript_builder"])
        self.assertIn("Add PubMed record to reference register", code)
        self.assertIn("Add Crossref record to reference register", code)
        self.assertIn("mb_reference_import_pending", code)
        cleanup = ast.unparse(self.functions["clear_account_scoped_session_data"])
        self.assertIn("mb_reference_import_pending", cleanup)


if __name__ == "__main__":
    unittest.main()
