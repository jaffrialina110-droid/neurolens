"""Static contract checks for the isolated NeuroLens staging app."""

import ast
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
APP_PATH = ROOT / "app.py"


class StagingAppContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = APP_PATH.read_text(encoding="utf-8")
        cls.tree = ast.parse(cls.source, filename=str(APP_PATH))
        cls.functions = {
            node.name
            for node in cls.tree.body
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
        }
        cls.assignments = {}
        for node in cls.tree.body:
            if isinstance(node, ast.Assign):
                for target in node.targets:
                    if isinstance(target, ast.Name):
                        try:
                            cls.assignments[target.id] = ast.literal_eval(node.value)
                        except (ValueError, TypeError):
                            pass

    def test_every_navigation_item_has_a_route(self):
        navigation = self.assignments["NEUROLENS_NAVIGATION"]
        routes = self.assignments["NEUROLENS_PAGE_FUNCTIONS"]
        self.assertTrue(navigation)
        self.assertTrue(set(navigation).issubset(routes))

    def test_every_visible_page_has_an_implemented_function(self):
        navigation = self.assignments["NEUROLENS_NAVIGATION"]
        routes = self.assignments["NEUROLENS_PAGE_FUNCTIONS"]
        for page in navigation:
            candidates = routes[page]
            self.assertTrue(
                any(name in self.functions for name in candidates),
                msg=f"No implemented page function for visible page: {page}",
            )

    def test_staging_status_page_is_visible(self):
        self.assertIn(
            "Staging Feature Status",
            self.assignments["NEUROLENS_NAVIGATION"],
        )
        self.assertIn("page_staging_feature_status", self.functions)

    def test_professional_world_preview_keeps_verification_and_payments_non_live(self):
        source = self._function_source("page_professional_world_preview")
        for marker in (
            "does not register professionals",
            "does not",
            "marked Verified only after checks pass",
            "A self-declared profile is not a verified professional",
            "Draft fee and commission calculator",
            "Illustrative figures only",
            "do not apply two commissions to the same payment",
            "not approved commercial terms",
            "No live sign-up or payment is enabled",
            "creator/owner account separate",
        ):
            self.assertIn(marker, source)

        self.assertEqual(
            self.assignments["NEUROLENS_PAGE_FUNCTIONS"]["Professional World"],
            ("page_professional_world_preview",),
        )
        self.assertIn("Professional World", self.assignments["NEUROLENS_NAVIGATION"])

    def test_rise_collective_preview_is_consent_first_and_not_claimed_as_live_care(self):
        source = self._function_source("page_rise_collective_preview")
        for marker in (
            "not an active recovery service",
            "No recovery status, health history or personal story is collected",
            "public visibility is never the default",
            "Peer mentors do not replace licensed clinicians",
            "separate, informed opt-in",
            "moderation, safeguarding and reporting",
        ):
            self.assertIn(marker, source)

        self.assertEqual(
            self.assignments["NEUROLENS_PAGE_FUNCTIONS"]["NeuroLens Rise Collective"],
            ("page_rise_collective_preview",),
        )
        self.assertIn("NeuroLens Rise Collective", self.assignments["NEUROLENS_NAVIGATION"])

    def test_welcome_dashboard_exposes_neurolens_world_portals(self):
        source = self._function_source("page_welcome")
        expected_portals = (
            "Brain & Lab World",
            "NeuroSocial World",
            "Healing World",
            "Research World",
            "Professional World",
            "NeuroLens Rise Collective",
            "Global Recovery Network",
            "Ayna AI Assistant",
            "AI & Human Challenges",
        )
        for portal in expected_portals:
            self.assertIn(portal, source)

        for route in (
            "Explore Brain",
            "NeuroSocial",
            "Personal Healing",
            "Research Library",
            "Ayna AI",
        ):
            self.assertIn(f'"{route}"', source)

        self.assertIn('"Preview"', source)
        self.assertIn('"Planned"', source)
        self.assertIn('disabled=True', source)

    def test_local_database_connections_enable_foreign_key_enforcement(self):
        source = self._function_source("get_local_db")
        self.assertIn('connection.execute("PRAGMA foreign_keys = ON")', source)
        self.assertLess(
            source.index('connection.execute("PRAGMA foreign_keys = ON")'),
            source.index("return connection"),
        )

    def test_active_database_path_can_target_a_host_persistent_volume(self):
        self.assertIn('os.environ.get("NEUROLENS_DB_PATH", "")', self.source)
        self.assertIn('DB_PATH = APP_DIR / "neurolens_data.db"', self.source)
        self.assertIn("DB_PATH.parent.mkdir(parents=True, exist_ok=True)", self.source)
        source = self._function_source("get_local_db")
        self.assertIn("str(DB_PATH)", source)
        self.assertIn("timeout=30", source)

    def test_progress_dashboard_counts_journal_without_loading_ciphertext(self):
        functions = [
            node for node in self.tree.body
            if isinstance(node, ast.FunctionDef)
            and node.name == "page_progress_dashboard"
        ]
        self.assertTrue(functions)
        # Python uses the last definition at runtime when a name is defined twice.
        source = ast.get_source_segment(self.source, functions[-1])
        self.assertIn("SELECT COUNT(*) AS total", source)
        self.assertIn("FROM journal_entries", source)
        self.assertNotIn("SELECT * FROM journal_entries", source)
        self.assertNotIn("encrypted_content", source)

    def _function_source(self, name):
        function = next(
            node for node in self.tree.body
            if isinstance(node, ast.FunctionDef) and node.name == name
        )
        return ast.get_source_segment(self.source, function)

    def test_owner_dashboard_requires_owner_authorization_before_records(self):
        source = self._function_source("page_owner_control_center")
        self.assertLess(source.index("if not is_neurolens_owner()"),
                        source.index("owner_recent_records("))

    def test_owner_dashboard_authorizes_before_metrics_and_tabs(self):
        source = self._function_source("page_owner_control_center")
        guard = source.index("if not is_neurolens_owner():")
        denial = source.index("return", guard)
        metrics = source.index("owner_safe_count(table)")
        tabs = source.index("st.tabs(")
        self.assertLess(guard, denial)
        self.assertLess(denial, metrics)
        self.assertLess(denial, tabs)

    def test_owner_dashboard_does_not_query_private_journal_or_healing_content(self):
        source = self._function_source("page_owner_control_center")
        forbidden = (
            "journal_entries",
            "journal_vault",
            "encrypted_content",
            "personal_healing_entries",
            "healing_checkins",
            "healing_reflections",
            "private_master_key",
            "private_ask_ayna_messages",
            "private_ask_ayna_conversations",
        )
        for marker in forbidden:
            self.assertNotIn(marker, source)

    def test_owner_record_helpers_use_explicit_table_and_query_allowlists(self):
        count_source = self._function_source("owner_safe_count")
        records_source = self._function_source("owner_recent_records")
        self.assertIn('"audit_logs"', count_source)
        self.assertIn('if table_name not in allowed_tables:', count_source)
        self.assertIn('if table_name not in allowed_queries:', records_source)
        self.assertIn('SELECT conversation_id, role, created_at', records_source)
        self.assertNotIn('SELECT * FROM ai_messages', records_source)

    def test_owner_audit_view_selects_only_explicit_metadata_fields(self):
        source = self._function_source("owner_recent_records")
        self.assertIn(
            "SELECT id, user_id, action, created_at\n            FROM audit_logs",
            source,
        )
        self.assertNotIn("SELECT *\n            FROM audit_logs", source)


    def test_owner_count_table_names_are_allowlisted_before_sql_interpolation(self):
        source = self._function_source("owner_safe_count")
        expected_tables = (
            "users",
            "ai_conversations",
            "ai_messages",
            "challenge_results",
            "research_bookmarks",
            "appointment_requests",
            "audit_logs",
        )
        for table in expected_tables:
            self.assertIn(f'"{table}"', source)
        self.assertLess(
            source.index("if table_name not in allowed_tables:"),
            source.index('f"SELECT COUNT(*) AS total FROM {table_name}"'),
        )
        self.assertIn("if table_name not in allowed_tables:\n        return 0", source)

    def test_owner_recent_records_reject_unknown_tables_before_database_access(self):
        source = self._function_source("owner_recent_records")
        guard = source.index("if table_name not in allowed_queries:")
        rejection = source.index("return []", guard)
        database_read = source.index("db_fetch_all(allowed_queries[table_name], (limit,))")
        self.assertLess(guard, rejection)
        self.assertLess(rejection, database_read)
        self.assertNotIn("db_fetch_all(table_name", source)
    def test_owner_recent_record_limit_is_parameterized(self):
        source = self._function_source("owner_recent_records")
        self.assertIn("LIMIT ?", source)
        self.assertIn("(limit,)", source)
        self.assertNotIn("LIMIT {limit}", source)

    def test_owner_recent_record_limit_is_a_bounded_exact_integer(self):
        source = self._function_source("owner_recent_records")
        self.assertIn("type(limit) is not int", source)
        self.assertIn("not 1 <= limit <= 100", source)
        self.assertLess(
            source.index("if type(limit) is not int"),
            source.index("db_fetch_all(allowed_queries[table_name], (limit,))"),
        )

    def test_owner_dashboard_record_requests_stay_within_limit_bounds(self):
        source = self._function_source("page_owner_control_center")
        expected_calls = (
            'owner_recent_records("users", 30)',
            'owner_recent_records("appointments", 50)',
            'owner_recent_records("bookmarks", 30)',
            'owner_recent_records("ai_usage", 30)',
            'owner_recent_records("audit", 30)',
        )
        for call in expected_calls:
            self.assertIn(call, source)
        self.assertTrue(all(limit <= 100 for limit in (30, 50, 30, 30, 30)))
    def test_private_vault_lockout_is_persisted_and_used_for_pin_and_recovery(self):
        self.assertIn("CREATE TABLE IF NOT EXISTS private_vault_lockouts", self.source)
        unlock = self._function_source("unlock_private_vault")
        attempt = self._function_source("verify_private_vault_pin_attempt")
        recovery = self._function_source("recover_private_vault")
        recovery_attempt = self._function_source("verify_and_recover_private_vault_pin")
        self.assertIn("verify_private_vault_pin_attempt(", unlock)
        self.assertIn('connection.execute("BEGIN IMMEDIATE")', attempt)
        self.assertIn("SELECT failed_attempts, locked_until FROM private_vault_lockouts", attempt)
        self.assertIn("valid_private_pin(pin)", attempt)
        self.assertIn("verify_secret(", attempt)
        self.assertIn('DELETE FROM private_vault_lockouts WHERE user_id = ?', attempt)
        self.assertNotIn("private_vault_lockout_state(", unlock)
        self.assertNotIn("record_private_vault_failure(", unlock)
        self.assertIn("verify_and_recover_private_vault_pin(", recovery)
        self.assertIn('connection.execute("BEGIN IMMEDIATE")', recovery_attempt)
        self.assertIn("SELECT failed_attempts, locked_until FROM private_vault_lockouts", recovery_attempt)
        self.assertIn("valid_private_recovery_code(recovery_code)", recovery_attempt)
        self.assertIn("verify_secret(", recovery_attempt)
        self.assertIn('DELETE FROM private_vault_lockouts WHERE user_id = ?', recovery_attempt)

    def test_staff_assignment_requires_existing_user_and_owner(self):
        function = next(
            node for node in self.tree.body
            if isinstance(node, ast.FunctionDef)
            and node.name == "create_staff_member"
        )
        source = ast.get_source_segment(self.source, function)
        self.assertIn("is_neurolens_owner()", source)
        self.assertIn("SELECT id FROM users WHERE id = ?", source)
        self.assertIn("if target is None:", source)
        self.assertLess(source.index("if target is None:"), source.index("INSERT INTO staff_members"))

    def test_owner_dashboard_exposes_staff_management_only_inside_owner_page(self):
        source = self._function_source("page_owner_control_center")
        self.assertIn('"Staff Management"', source)
        self.assertIn("create_staff_member(staff_user_id, staff_role)", source)
        self.assertIn("deactivate_staff_member(revoke_user_id)", source)

    def test_staff_deactivation_is_owner_only_and_preserves_record(self):
        function = next(
            node for node in self.tree.body
            if isinstance(node, ast.FunctionDef)
            and node.name == "deactivate_staff_member"
        )
        source = ast.get_source_segment(self.source, function)
        self.assertIn("is_neurolens_owner()", source)
        self.assertIn("SET status = 'inactive'", source)
        self.assertIn("WHERE user_id = ? AND status = 'active'", source)
        self.assertNotIn("DELETE FROM staff_members", source)

    def test_staff_permission_checks_are_bound_to_authenticated_session(self):
        source = self._function_source("staff_has_permission")
        self.assertIn('session_user = st.session_state.get("user")', source)
        self.assertIn('session_user.get("id") != user_id', source)
        self.assertIn('type(permission) is not str', source)
        self.assertLess(
            source.index('session_user.get("id") != user_id'),
            source.index("role = get_staff_role(user_id)"),
        )

    def test_staff_role_is_required_before_workspace_data_tabs_are_created(self):
        source = self._function_source("page_staff_workspace")
        role_lookup = source.index("role = get_staff_role(user_id)")
        denial_check = source.index("if not role:", role_lookup)
        denial_return = source.index("return", denial_check)
        tabs_created = source.index("st.tabs(", role_lookup)
        task_read = source.index("get_staff_tasks(user_id, role)", role_lookup)
        self.assertLess(role_lookup, denial_check)
        self.assertLess(denial_check, denial_return)
        self.assertLess(denial_return, tabs_created)
        self.assertLess(denial_return, task_read)
    def test_staff_project_and_team_reads_are_permission_gated(self):
        source = self._function_source("page_staff_workspace")
        projects_tab = source.index("with tab_projects:")
        project_read = source.index("projects = get_staff_projects(user_id)", projects_tab)
        team_gate = source.index('if "view_staff" in permissions:')
        team_read = source.index("members = get_staff_directory(user_id)", team_gate)
        self.assertLess(projects_tab, project_read)
        self.assertLess(team_gate, team_read)
        self.assertNotIn("db_fetch_all(", source[team_gate:])
        self.assertNotIn("SELECT *", source[team_gate:])
    def test_staff_team_directory_omits_personal_email_addresses(self):
        source = self._function_source("page_staff_workspace")
        team_start = source.index('if "view_staff" in permissions:')
        team_end = source.index('else:', team_start)
        team_block = source[team_start:team_end]
        directory_source = self._function_source("get_staff_directory")
        self.assertIn("get_staff_directory(user_id)", team_block)
        self.assertIn("SELECT id, role, status, created_at", directory_source)
        self.assertIn("FROM staff_members", directory_source)
        self.assertNotIn("users.email", directory_source)
        self.assertNotIn("users.email", directory_source)
        self.assertNotIn("JOIN users", directory_source)

    def test_staff_project_reads_require_authenticated_project_permission(self):
        source = self._function_source("get_staff_projects")
        self.assertIn('session_user = st.session_state.get("user")', source)
        self.assertIn('session_user.get("id") != user_id', source)
        self.assertIn('staff_has_permission(user_id, "view_projects")', source)
        self.assertLess(source.index('session_user.get("id") != user_id'), source.index('db_fetch_all('))
        self.assertLess(source.index('staff_has_permission(user_id, "view_projects")'), source.index('db_fetch_all('))
        self.assertIn("SELECT id, title, description, status, created_at", source)
        self.assertNotIn("SELECT *", source)

    def test_staff_task_reads_are_bound_to_authenticated_user(self):
        source = self._function_source("get_staff_tasks")
        self.assertIn('session_user = st.session_state.get("user")', source)
        self.assertIn('session_user.get("id") != user_id', source)
        self.assertLess(
            source.index('session_user.get("id") != user_id'),
            source.index("trusted_role = get_staff_role(user_id)"),
        )

    def test_staff_task_updates_are_bound_to_authenticated_user(self):
        source = self._function_source("update_staff_task")
        self.assertIn('session_user = st.session_state.get("user")', source)
        self.assertIn('session_user.get("id") != user_id', source)
        self.assertLess(
            source.index('session_user.get("id") != user_id'),
            source.index("trusted_role = get_staff_role(user_id)"),
        )

    def test_staff_task_reads_select_only_workspace_fields(self):
        source = self._function_source("get_staff_tasks")
        self.assertIn(
            "SELECT id, title, description, category, assigned_to,",
            source,
        )
        self.assertIn(
            "SELECT id, title, description, category, status,",
            source,
        )
        self.assertNotIn("SELECT *", source)
        self.assertNotIn("users.email", source)
        self.assertNotIn("LEFT JOIN users", source)

    def test_staff_record_lookup_rejects_invalid_user_id_before_database_access(self):
        source = self._function_source("get_staff_record")
        guard = source.index("if type(user_id) is not str or not user_id.strip():")
        rejection = source.index("return None", guard)
        database_setup = source.index("initialize_staff_tables()")
        database_read = source.index("db_fetch_one(")
        self.assertLess(guard, rejection)
        self.assertLess(rejection, database_setup)
        self.assertLess(database_setup, database_read)

    def test_staff_role_lookup_selects_only_required_staff_fields(self):
        source = self._function_source("get_staff_record")
        self.assertIn(
            "SELECT staff_members.user_id, staff_members.role, staff_members.status",
            source,
        )
        self.assertNotIn("staff_members.*", source)
        self.assertNotIn("users.email", source)

    def test_staff_role_rejects_unknown_persisted_role_values(self):
        source = self._function_source("get_staff_role")
        self.assertIn('role = record.get("role")', source)
        self.assertIn("return role if role in STAFF_ROLES else None", source)
    def test_staff_member_creation_requires_owner_authorization(self):
        source = self._function_source("create_staff_member")
        owner_guard = source.index(
            "if not require_login() or not is_neurolens_owner():"
        )
        rejection = source.index("return False", owner_guard)
        database_setup = source.index("initialize_staff_tables()")
        self.assertLess(owner_guard, rejection)
        self.assertLess(rejection, database_setup)

    def test_staff_task_creation_requires_permission_and_active_assignee(self):
        source = self._function_source("create_staff_task")
        self.assertIn('staff_has_permission(created_by, "create_tasks")', source)
        self.assertIn('session_user = st.session_state.get("user")', source)
        self.assertIn('session_user.get("id") != created_by', source)
        self.assertLess(
            source.index('session_user = st.session_state.get("user")'),
            source.index('staff_has_permission(created_by, "create_tasks")'),
        )
        self.assertIn("if not get_staff_record(assigned_to):", source)
        self.assertIn("return db_execute(", source)
        self.assertIn("title.strip()", source)
        self.assertIn("category.strip()", source)
        self.assertLess(
            source.index('staff_has_permission(created_by, "create_tasks")'),
            source.index("db_execute("),
        )
        self.assertLess(
            source.index("if not get_staff_record(assigned_to):"),
            source.index("db_execute("),
        )

    def test_staff_task_creation_rejects_malformed_input_types(self):
        source = self._function_source("create_staff_task")
        for check in (
            "type(title) is not str",
            "type(description) is not str",
            "type(category) is not str",
            "type(assigned_to) is not str",
            "type(created_by) is not str",
        ):
            self.assertIn(check, source)

    def test_staff_member_creation_validates_inputs_and_returns_database_result(self):
        source = self._function_source("create_staff_member")
        self.assertIn("type(user_id) is not str", source)
        self.assertIn("not user_id.strip()", source)
        self.assertIn("type(role) is not str", source)
        self.assertIn("role not in STAFF_ROLES", source)
        self.assertIn("connection.execute(", source)
        self.assertIn("connection.commit()", source)
        self.assertIn("connection.rollback()", source)
        self.assertIn("connection.close()", source)
        self.assertIn("return True", source)

    def test_staff_task_reads_resolve_role_from_persisted_staff_record(self):
        source = self._function_source("get_staff_tasks")
        self.assertIn("trusted_role = get_staff_role(user_id)", source)
        self.assertIn('if not staff_has_permission(user_id, "view_tasks"):', source)
        self.assertIn("if not trusted_role:", source)
        self.assertLess(
            source.index('if not staff_has_permission(user_id, "view_tasks"):'),
            source.index("trusted_role = get_staff_role(user_id)"),
        )
        self.assertLess(
            source.index("trusted_role = get_staff_role(user_id)"),
            source.index("if not trusted_role:"),
        )
        self.assertIn('if trusted_role == "Admin":', source)
        self.assertNotIn('if role == "Admin":', source)
        self.assertIn("WHERE assigned_to = ?", source)

    def test_staff_task_updates_do_not_trust_caller_supplied_admin_role(self):
        source = self._function_source("update_staff_task")
        self.assertIn("trusted_role = get_staff_role(user_id)", source)
        self.assertIn("if not trusted_role:", source)
        self.assertIn('if trusted_role == "Admin":', source)
        self.assertNotIn('if role == "Admin":', source)
        self.assertIn("WHERE id = ? AND assigned_to = ?", source)
    def test_staff_task_update_rejects_invalid_task_ids_and_status_types(self):
        source = self._function_source("update_staff_task")
        self.assertIn("type(task_id) is not int", source)
        self.assertIn("task_id <= 0", source)
        self.assertIn("type(status) is not str", source)
        self.assertIn("status not in allowed_statuses", source)
        self.assertLess(
            source.index("if ("),
            source.index("trusted_role = get_staff_role(user_id)"),
        )

    def test_staff_task_update_returns_database_operation_result(self):
        source = self._function_source("update_staff_task")
        self.assertEqual(source.count("return db_execute("), 2)
        self.assertNotIn("    return True", source)

    def test_staff_workspace_only_reports_task_update_success_when_saved(self):
        source = self._function_source("page_staff_workspace")
        update_at = source.index("updated = update_staff_task(")
        success_at = source.index('st.success(translate_text("Task status updated.", language))', update_at)
        failure_at = source.index('st.error(translate_text("Task status could not be updated. Please try again.", language))', update_at)
        self.assertLess(update_at, success_at)
        self.assertLess(success_at, failure_at)
        self.assertIn("if updated:", source[update_at:success_at])
    def test_staff_workspace_does_not_query_private_user_content(self):
        source = self._function_source("page_staff_workspace")
        forbidden = (
            "journal_entries",
            "journal_vault",
            "encrypted_content",
            "personal_healing_entries",
            "healing_checkins",
            "healing_reflections",
            "private_master_key",
            "ai_messages",
            "private_ask_ayna_messages",
            "private_ask_ayna_conversations",
        )
        for marker in forbidden:
            self.assertNotIn(marker, source)

    def test_private_vault_entry_points_validate_authenticated_user_ids(self):
        for name in ("create_private_vault", "unlock_private_vault", "recover_private_vault"):
            source = self._function_source(name)
            self.assertIn('st.session_state.get("user_id")', source)
            self.assertIn('type(user_id) is not str', source)
            self.assertIn('len(user_id) > 256', source)
            self.assertIn('any(character.isspace() for character in user_id)', source)

    def test_private_vault_unlock_rejects_malformed_pin_inside_atomic_attempt(self):
        unlock = self._function_source("unlock_private_vault")
        source = self._function_source("verify_private_vault_pin_attempt")
        transaction = source.index('connection.execute("BEGIN IMMEDIATE")')
        validation = source.index("valid_private_pin(pin)")
        secret_check = source.index("verify_secret(", validation)
        self.assertIn("verify_private_vault_pin_attempt(", unlock)
        self.assertLess(transaction, validation)
        self.assertLess(validation, secret_check)

    def test_private_vault_recovery_verification_and_pin_rotation_are_atomic(self):
        source = self._function_source("verify_and_recover_private_vault_pin")
        update_at = source.index('UPDATE journal_vault')
        transaction_at = source.index('connection.execute("BEGIN IMMEDIATE")')
        lockout_reset_at = source.index(
            'DELETE FROM private_vault_lockouts WHERE user_id = ?'
        )
        commit_at = source.index("connection.commit()", lockout_reset_at)
        recovery_check_at = source.index("verify_secret(")
        self.assertLess(transaction_at, recovery_check_at)
        self.assertLess(recovery_check_at, update_at)
        self.assertLess(update_at, lockout_reset_at)
        self.assertLess(lockout_reset_at, commit_at)
        self.assertIn("if cursor.rowcount != 1:", source)
        self.assertIn("connection.rollback()", source)
        self.assertIn("except (sqlite3.Error, KeyError, TypeError, ValueError):", source)

    def test_private_ebook_crud_requires_login_and_unlocked_vault(self):
        save = self._function_source("save_ebook_chapter")
        read = self._function_source("load_ebook_chapters")
        delete = self._function_source("delete_ebook_chapter")
        for source in (save, read, delete):
            self.assertIn("if not require_login():", source)
            self.assertIn("private_session_master_key()", source)
            self.assertIn("st.session_state.user_id", source)
        self.assertIn("save_ebook_chapter_record(", save)
        self.assertIn("load_ebook_chapter_records(", read)
        self.assertIn("delete_ebook_chapter_record(", delete)
        self.assertIn("encrypt_private_data(value, master_key)", save)
        self.assertIn("decrypt_private_data(value, master_key)", read)
        repository_source = (ROOT / "modules" / "ebook_repository.py").read_text(encoding="utf-8")
        self.assertIn("WHERE id = ? AND user_id = ?", repository_source)
        self.assertIn("initialize_ebook_schema(connection)", self._function_source(
            "initialize_ebook_database"
        ))

    def test_private_journal_crud_is_bound_to_authenticated_owner(self):
        save = self._function_source("save_private_journal_entry")
        read = self._function_source("get_private_journal_entries")
        delete = self._function_source("delete_private_journal_entry")
        for source in (save, read, delete):
            self.assertIn("if not require_login():", source)
            self.assertIn("private_session_master_key()", source)
        self.assertIn("if not private_session_active()", self._function_source("private_session_master_key"))
        self.assertIn("st.session_state.user_id,", save)
        self.assertIn("WHERE user_id = ?", read)
        self.assertIn("st.session_state.user_id,", read)
        self.assertIn("WHERE id = ? AND user_id = ?", delete)
        self.assertIn("st.session_state.user_id", delete)

    def test_private_journal_crud_validates_input_and_session_key(self):
        key_helper = self._function_source("private_session_master_key")
        save = self._function_source("save_private_journal_entry")
        read = self._function_source("get_private_journal_entries")
        delete = self._function_source("delete_private_journal_entry")
        self.assertIn("Fernet(master_key)", key_helper)
        self.assertIn("clear_private_session()", key_helper)
        self.assertIn("len(content) > 100000", save)
        self.assertIn("WHERE user_id = ?", read)
        self.assertIn("InvalidToken", read)
        self.assertIn('re.fullmatch(r"[a-f0-9]{32}", entry_id)', delete)
        self.assertIn("WHERE id = ? AND user_id = ?", delete)

    def test_private_session_rejects_malformed_or_missing_activity_state(self):
        source = self._function_source("private_session_active")
        self.assertIn('st.session_state.get("private_last_activity")', source)
        self.assertIn('type(last) is not datetime', source)
        self.assertIn('st.session_state.get("authenticated") is not True', source)
        self.assertIn('st.session_state.get("private_unlocked") is not True', source)
        self.assertIn("except (OverflowError, TypeError, ValueError):", source)
        self.assertIn("clear_private_session()", source)

    def test_private_session_is_bound_to_account_and_login_session(self):
        source = self._function_source("private_session_active")
        for marker in (
            "bound_user_id != current_user_id",
            "bound_auth_id != current_auth_id",
            'st.session_state.get("authenticated") is not True',
            "private_session_expired(elapsed, timeout_seconds)",
            "clear_private_session()",
        ):
            self.assertIn(marker, source)

    def test_logout_clears_private_key_before_invalidating_authentication(self):
        page_source = self._function_source("page_account")
        self.assertIn("logout_current_session()", page_source)
        source = self._function_source("logout_current_session")
        clear_at = source.index("clear_private_session()")
        auth_clear_at = source.index("st.session_state.authenticated = False")
        user_clear_at = source.index("st.session_state.user_id = None")
        self.assertLess(clear_at, auth_clear_at)
        self.assertLess(auth_clear_at, user_clear_at)
        self.assertIn('st.session_state.pop("auth_session_id", None)', source[:auth_clear_at])

    def test_private_journal_read_handles_malformed_encrypted_payloads(self):
        source = self._function_source("get_private_journal_entries")
        self.assertIn('entry.get("encrypted_content")', source)
        self.assertIn('type(encrypted_content) is not str', source)
        self.assertIn("or not encrypted_content", source)
        self.assertIn('content = "[Unable to decrypt entry]"', source)
        self.assertIn("AttributeError", source)
        self.assertIn("RuntimeError", source)

    def test_private_journal_secret_forms_clear_pin_and_recovery_inputs(self):
        source = self._function_source("page_private_journal")
        for form_name in (
            "create_private_vault_form",
            "unlock_private_vault_form",
            "recover_private_vault_form",
        ):
            self.assertIn(f'st.form("{form_name}", clear_on_submit=True)', source)
        self.assertIn("st.form_submit_button", source)

    def test_private_journal_entry_label_handles_malformed_timestamps(self):
        source = self._function_source("private_journal_entry_label")
        self.assertIn("datetime.fromisoformat(created_at)", source)
        self.assertIn('return "Date unavailable"', source)
        page = self._function_source("page_private_journal")
        self.assertIn("private_journal_entry_label(entry.get(\"created_at\"))", page)

    def test_private_journal_page_provides_explicit_lock_action(self):
        source = self._function_source("page_private_journal")
        lock_at = source.index('if st.button(translate_text("Lock My Journal", language))')
        clear_at = source.index("clear_private_session()", lock_at)
        rerun_at = source.index("st.rerun()", clear_at)
        self.assertLess(lock_at, clear_at)
        self.assertLess(clear_at, rerun_at)

    def test_only_one_application_startup_guard_exists(self):
        guards = []
        for node in ast.walk(self.tree):
            if not isinstance(node, ast.If):
                continue
            test = node.test
            if (
                isinstance(test, ast.Compare)
                and isinstance(test.left, ast.Name)
                and test.left.id == "__name__"
                and len(test.ops) == 1
                and isinstance(test.ops[0], ast.Eq)
                and len(test.comparators) == 1
                and isinstance(test.comparators[0], ast.Constant)
                and test.comparators[0].value == "__main__"
            ):
                guards.append(node)
        self.assertEqual(len(guards), 1)


    def test_database_write_errors_do_not_expose_driver_details(self):
        source = self._function_source("db_execute")
        self.assertIn(
            'st.error("Database operation failed. Please try again.")',
            source,
        )
        self.assertIn("except sqlite3.Error:", source)
        self.assertNotIn("as exc", source)
        self.assertNotIn("{exc}", source)


    def test_research_provider_errors_do_not_expose_exception_details(self):
        source = self._function_source("search_europe_pmc")
        self.assertIn(
            'st.error("Research search is temporarily unavailable. Please try again.")',
            source,
        )
        self.assertIn("except Exception:", source)
        self.assertNotIn("as exc", source)
        self.assertNotIn("{exc}", source)

    def test_supabase_initialization_does_not_retain_raw_exception_details(self):
        self.assertNotIn("supabase_error", self.source)
        self.assertIn("except Exception:", self.source)


    def test_friend_graph_and_minigames_remain_isolated_from_app_entrypoint(self):
        self.assertNotIn("modules.legacy_friend_store", self.source)
        self.assertNotIn("modules.friend_minigames", self.source)
        self.assertNotIn("from modules import legacy_friend_store", self.source)
        self.assertNotIn("from modules import friend_minigames", self.source)

    def test_private_ask_ayna_page_is_exposed_and_implemented(self):
        navigation = self.assignments["NEUROLENS_NAVIGATION"]
        routes = self.assignments["NEUROLENS_PAGE_FUNCTIONS"]
        self.assertIn("Private Ask Ayna", navigation)
        self.assertIn("Private Ask Ayna", routes)
        self.assertIn("page_private_ask_ayna", routes["Private Ask Ayna"])
        self.assertIn("page_private_ask_ayna", self.functions)

        status_source = self._function_source("page_staging_feature_status")
        self.assertIn("Private Ask Ayna", status_source)
        self.assertIn("Staging UI and encrypted storage integrated", status_source)
        self.assertIn("Full hosted privacy review remains pending", status_source)

    def test_neurosocial_route_is_exposed_but_postgres_runtime_is_explicitly_gated(self):
        navigation = self.assignments["NEUROLENS_NAVIGATION"]
        routes = self.assignments["NEUROLENS_PAGE_FUNCTIONS"]
        self.assertIn("NeuroSocial", navigation)
        self.assertIn("page_neurosocial", routes["NeuroSocial"])
        self.assertIn("page_neurosocial", self.functions)

        page_source = self._function_source("page_neurosocial")
        self.assertIn("render_staging_neurosocial", page_source)
        self.assertIn('authenticated=st.session_state.get("authenticated") is True', page_source)

        runtime_path = ROOT / "modules" / "postgres_neurosocial_runtime.py"
        runtime_source = runtime_path.read_text(encoding="utf-8")
        self.assertIn('NEUROLENS_ENABLE_POSTGRES_NEUROSOCIAL', runtime_source)
        self.assertIn('!= "1"', runtime_source)
        self.assertIn("staging_database_connection", runtime_source)
        self.assertNotIn("sqlite", runtime_source.lower())

        status_source = self._function_source("page_staging_feature_status")
        self.assertIn("NeuroSocial PostgreSQL staging integration", status_source)
        self.assertIn("disabled by default", status_source)


    def test_research_library_description_is_not_duplicated(self):
        source = self._function_source("page_research_library")
        description = (
            "Search scientific publications in neuroscience, mental health, "
            "cognition, behavior and related fields."
        )
        self.assertEqual(source.count(description), 1)


if __name__ == "__main__":
    unittest.main()
