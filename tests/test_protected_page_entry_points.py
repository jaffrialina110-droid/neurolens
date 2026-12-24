"""Static regression tests for protected Streamlit page entry points."""

import ast
import unittest
from pathlib import Path


class ProtectedPageEntryPointTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        source = Path(__file__).resolve().parents[1] / "app.py"
        cls.tree = ast.parse(source.read_text(encoding="utf-8"))
        cls.functions = {}
        for node in ast.walk(cls.tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                cls.functions.setdefault(node.name, []).append(node)

    def assert_page_revalidates_login(self, name):
        self.assertIn(name, self.functions)
        for definition in self.functions[name]:
            calls = [
                node
                for node in ast.walk(definition)
                if isinstance(node, ast.Call)
                and isinstance(node.func, ast.Name)
                and node.func.id == "require_login"
            ]
            self.assertTrue(
                calls,
                f"{name} definition at line {definition.lineno} must call require_login()",
            )

    def test_account_page_revalidates_authenticated_session(self):
        self.assert_page_revalidates_login("page_account")

    def test_progress_dashboard_revalidates_login(self):
        self.assert_page_revalidates_login("page_progress_dashboard")

    def test_progress_dashboard_has_single_page_definition(self):
        self.assertEqual(len(self.functions.get("page_progress_dashboard", [])), 1)

    def test_legacy_appointments_page_revalidates_login(self):
        self.assert_page_revalidates_login("page_appointments")

    def test_owner_control_center_revalidates_login(self):
        self.assert_page_revalidates_login("page_owner_control_center")

    def test_staff_workspace_revalidates_login(self):
        self.assert_page_revalidates_login("page_staff_workspace")

    def test_personal_healing_revalidates_login(self):
        self.assert_page_revalidates_login("page_personal_healing")

    def test_private_vault_unlock_clears_previous_master_key_before_attempt(self):
        definition = self.functions["unlock_private_vault"][-1]
        calls = [
            node for node in ast.walk(definition)
            if isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
        ]
        self.assertIn("clear_private_session", [node.func.id for node in calls])

    def test_private_vault_pin_and_recovery_share_attempt_lockout(self):
        for name in ("unlock_private_vault", "recover_private_vault"):
            definition = self.functions[name][-1]
            calls = [
                node for node in ast.walk(definition)
                if isinstance(node, ast.Call)
                and isinstance(node.func, ast.Name)
            ]
            called_names = {node.func.id for node in calls}
            self.assertIn("private_vault_attempts_blocked", called_names)
        recovery = self.functions["recover_private_vault"][-1]
        called_names = {
            node.func.id for node in ast.walk(recovery)
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
        }
        self.assertIn("record_private_vault_failure", called_names)

    def test_private_vault_recovery_rotates_recovery_credentials(self):
        definition = self.functions["rotate_private_vault_credentials"][-1]
        constants = [
            node.value for node in ast.walk(definition)
            if isinstance(node, ast.Constant) and isinstance(node.value, str)
        ]
        sql = " ".join(constants).lower()
        self.assertIn("recovery_salt = ?", sql)
        self.assertIn("recovery_hash = ?", sql)
        self.assertIn("recovery_wrapped_key = ?", sql)
        self.assertIn("where user_id = ?", sql)
        recovery = self.functions["recover_private_vault"][-1]
        calls = [
            node.func.id if isinstance(node.func, ast.Name)
            else node.func.attr
            for node in ast.walk(recovery)
            if isinstance(node, ast.Call)
            and isinstance(node.func, (ast.Name, ast.Attribute))
        ]
        self.assertIn("token_urlsafe", calls)
        self.assertIn("hash_secret", calls)
        self.assertIn("derive_encryption_key", calls)
        self.assertIn("rotate_private_vault_credentials", calls)

    def test_recovery_page_displays_rotated_recovery_code(self):
        definition = self.functions["page_private_journal"][-1]
        calls = [
            node.func.id if isinstance(node.func, ast.Name)
            else node.func.attr
            for node in ast.walk(definition)
            if isinstance(node, ast.Call)
            and isinstance(node.func, (ast.Name, ast.Attribute))
        ]
        self.assertIn("recover_private_vault", calls)
        self.assertIn("code", calls)

    def test_private_vault_attempts_are_persisted_per_user(self):
        schema = self.functions["initialize_private_journal"][-1]
        schema_text = " ".join(
            node.value for node in ast.walk(schema)
            if isinstance(node, ast.Constant) and isinstance(node.value, str)
        ).lower()
        self.assertIn("journal_vault_attempts", schema_text)
        self.assertIn("user_id text primary key", schema_text)
        self.assertIn("lock_until real", schema_text)
        blocked = self.functions["private_vault_attempts_blocked"][-1]
        recorded = self.functions["record_private_vault_failure"][-1]
        for definition in (blocked, recorded):
            names = {
                node.func.id for node in ast.walk(definition)
                if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
            }
            self.assertIn("get_local_db", names)
        recorded_sql = " ".join(
            node.value for node in ast.walk(recorded)
            if isinstance(node, ast.Constant) and isinstance(node.value, str)
        ).lower()
        self.assertIn("on conflict(user_id)", recorded_sql)
        self.assertIn("begin immediate", recorded_sql)

    def test_private_journal_revalidates_login(self):
        self.assert_page_revalidates_login("page_private_journal")

    def test_personal_ebook_revalidates_login(self):
        self.assert_page_revalidates_login("page_personal_ebook")

    def test_recovery_space_revalidates_login(self):
        self.assert_page_revalidates_login("page_recovery_space")

    def test_ayna_ai_revalidates_login(self):
        self.assert_page_revalidates_login("page_ayna_ai")

    def test_photo_studio_has_single_page_definition(self):
        self.assertEqual(len(self.functions.get("page_photo_studio", [])), 1)

    def test_photo_filter_helper_definitions_are_unique(self):
        self.assertEqual(len(self.functions.get("apply_photo_filter", [])), 1)
        self.assertEqual(len(self.functions.get("add_photo_text", [])), 1)

    def test_application_entry_point_has_single_definition(self):
        self.assertEqual(len(self.functions.get("run_neurolens", [])), 1)

    def test_owner_access_revalidates_configured_active_database_identity(self):
        self.assertIn("is_neurolens_owner", self.functions)
        definition = self.functions["is_neurolens_owner"][-1]
        calls = [
            node for node in ast.walk(definition)
            if isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id == "get_local_db"
        ]
        self.assertTrue(calls, "Owner access must query the live database")
        sql_literals = [
            node.value.lower()
            for node in ast.walk(definition)
            if isinstance(node, ast.Constant)
            and isinstance(node.value, str)
        ]
        sql = " ".join(sql_literals)
        self.assertIn("lower(email)", sql)
        self.assertIn("active = 1", sql)

    def test_staff_permissions_derive_from_active_database_role(self):
        for name in ("get_staff_tasks", "update_staff_task"):
            self.assertIn(name, self.functions)
            definition = self.functions[name][-1]
            role_checks = [
                node for node in ast.walk(definition)
                if isinstance(node, ast.Call)
                and isinstance(node.func, ast.Name)
                and node.func.id == "get_staff_role"
            ]
            self.assertTrue(
                role_checks,
                f"{name} must derive role from the active database record",
            )

    def test_research_project_create_and_edit_require_admin_permission(self):
        for name, audit_action in (
            ("create_staff_research_project", "staff_research_project_created"),
            ("update_staff_research_project", "staff_research_project_updated"),
        ):
            self.assertIn(name, self.functions)
            definition = self.functions[name][-1]
            calls = [
                node for node in ast.walk(definition)
                if isinstance(node, ast.Call)
                and isinstance(node.func, ast.Name)
            ]
            called_names = {node.func.id for node in calls}
            self.assertIn("staff_has_permission", called_names)
            self.assertIn("_execute_staff_change_with_audit", called_names)
            constants = [
                node.value for node in ast.walk(definition)
                if isinstance(node, ast.Constant) and isinstance(node.value, str)
            ]
            self.assertIn("authenticated", constants)
            self.assertIn("manage_projects", constants)
            self.assertIn(audit_action, constants)

    def test_project_write_and_audit_share_one_transaction(self):
        self.assertIn("_execute_staff_change_with_audit", self.functions)
        definition = self.functions[
            "_execute_staff_change_with_audit"
        ][-1]
        calls = [
            node for node in ast.walk(definition)
            if isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
        ]
        called_methods = {node.func.attr for node in calls}
        self.assertIn("execute", called_methods)
        self.assertIn("commit", called_methods)
        self.assertIn("rollback", called_methods)
        self.assertIn("close", called_methods)
        constants = [
            node.value for node in ast.walk(definition)
            if isinstance(node, ast.Constant) and isinstance(node.value, str)
        ]
        sql = " ".join(constants).lower()
        self.assertIn("insert into audit_logs", sql)
        self.assertIn("the staff operation could not be completed", sql)

    def test_project_audit_history_is_authenticated_and_admin_only(self):
        self.assertIn("get_staff_research_project_audit_history", self.functions)
        definition = self.functions[
            "get_staff_research_project_audit_history"
        ][-1]
        calls = [
            node for node in ast.walk(definition)
            if isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
        ]
        called_names = {node.func.id for node in calls}
        self.assertIn("staff_has_permission", called_names)
        self.assertIn("db_fetch_all", called_names)
        constants = [
            node.value for node in ast.walk(definition)
            if isinstance(node, ast.Constant) and isinstance(node.value, str)
        ]
        self.assertIn("authenticated", constants)
        self.assertIn("manage_projects", constants)
        sql_constants = [value for value in constants if "staff_research_project_created" in value]
        self.assertTrue(sql_constants)
        self.assertIn("staff_research_project_updated", sql_constants[0])

    def test_staff_data_reads_bind_authenticated_session_identity(self):
        for name in (
            "get_staff_tasks",
            "get_staff_research_projects",
            "get_active_staff_directory",
        ):
            self.assertIn(name, self.functions)
            definition = self.functions[name][-1]
            constants = [
                node.value for node in ast.walk(definition)
                if isinstance(node, ast.Constant) and isinstance(node.value, str)
            ]
            self.assertIn("authenticated", constants)
            self.assertIn("user", constants)
            self.assertIn("id", constants)

    def test_staff_project_editor_is_permission_gated(self):
        self.assertIn("page_staff_workspace", self.functions)
        definition = self.functions["page_staff_workspace"][-1]
        calls = [
            node for node in ast.walk(definition)
            if isinstance(node, ast.Call)
            and isinstance(node.func, (ast.Name, ast.Attribute))
        ]
        called_names = {
            node.func.id if isinstance(node.func, ast.Name)
            else node.func.attr
            for node in calls
        }
        self.assertIn("create_staff_research_project", called_names)
        self.assertIn("update_staff_research_project", called_names)
        page_source = ast.get_source_segment(
            Path(__file__).resolve().parents[1].joinpath("app.py").read_text(
                encoding="utf-8"
            ),
            definition,
        )
        self.assertIn("st.form(", page_source)
        self.assertIn("st.form_submit_button(", page_source)

    def test_staff_task_creation_requires_authenticated_admin_and_audit(self):
        self.assertIn("create_staff_task", self.functions)
        definition = self.functions["create_staff_task"][-1]
        calls = [
            node for node in ast.walk(definition)
            if isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
        ]
        called_names = {node.func.id for node in calls}
        self.assertIn("staff_has_permission", called_names)
        self.assertIn("_execute_staff_change_with_audit", called_names)
        self.assertIn("SELECT 1", " ".join(
            node.value for node in ast.walk(definition)
            if isinstance(node, ast.Constant) and isinstance(node.value, str)
        ))
        self.assertIn("_execute_staff_change_with_audit", called_names)
        constants = [
            node.value for node in ast.walk(definition)
            if isinstance(node, ast.Constant) and isinstance(node.value, str)
        ]
        self.assertIn("authenticated", constants)
        self.assertIn("staff_task_created", constants)

    def test_staff_workspace_exposes_admin_task_creation_form(self):
        self.assertIn("page_staff_workspace", self.functions)
        definition = self.functions["page_staff_workspace"][-1]
        calls = [
            node for node in ast.walk(definition)
            if isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
        ]
        called_names = {
            node.func.id if isinstance(node.func, ast.Name)
            else node.func.attr
            for node in calls
            if isinstance(node.func, (ast.Name, ast.Attribute))
        }
        self.assertIn("create_staff_task", called_names)
        self.assertIn("get_active_staff_directory", called_names)
        page_source = ast.get_source_segment(
            Path(__file__).resolve().parents[1].joinpath("app.py").read_text(
                encoding="utf-8"
            ),
            definition,
        )
        self.assertIn("st.form(", page_source)
        self.assertIn("st.form_submit_button(", page_source)

    def test_staff_task_update_binds_session_identity_and_permission(self):
        self.assertIn("update_staff_task", self.functions)
        definition = self.functions["update_staff_task"][-1]
        calls = [
            node for node in ast.walk(definition)
            if isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id == "staff_has_permission"
        ]
        self.assertTrue(calls, "Task updates must enforce update_tasks permission")
        attributes = [
            node.attr for node in ast.walk(definition)
            if isinstance(node, ast.Attribute)
        ]
        self.assertIn("session_state", attributes)
        constants = [
            node.value for node in ast.walk(definition)
            if isinstance(node, ast.Constant) and isinstance(node.value, str)
        ]
        self.assertIn("authenticated", constants)
        self.assertIn("staff_task_status_updated", constants)

    def test_staff_role_assignment_is_owner_authorized_and_audited(self):
        self.assertIn("create_staff_member", self.functions)
        definition = self.functions["create_staff_member"][-1]
        calls = [
            node for node in ast.walk(definition)
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
        ]
        called_names = {node.func.id for node in calls}
        self.assertIn("is_neurolens_owner", called_names)
        self.assertIn("_execute_staff_change_with_audit", called_names)
        self.assertIn("active = 1", " ".join(
            node.value for node in ast.walk(definition)
            if isinstance(node, ast.Constant) and isinstance(node.value, str)
        ))
        self.assertIn("_execute_staff_change_with_audit", called_names)
        constants = [
            node.value for node in ast.walk(definition)
            if isinstance(node, ast.Constant) and isinstance(node.value, str)
        ]
        self.assertIn("staff_member_role_assigned", constants)
        self.assertIn("active = 1", " ".join(constants))

    def test_staff_audit_history_is_admin_scoped_and_action_allowlisted(self):
        self.assertIn("get_staff_audit_history", self.functions)
        definition = self.functions["get_staff_audit_history"][-1]
        calls = [
            node for node in ast.walk(definition)
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
        ]
        called_names = {node.func.id for node in calls}
        self.assertIn("staff_has_permission", called_names)
        self.assertIn("db_fetch_all", called_names)
        sql_constants = [
            node.value for node in ast.walk(definition)
            if isinstance(node, ast.Constant)
            and isinstance(node.value, str)
            and "staff_member_role_assigned" in node.value
        ]
        self.assertTrue(sql_constants)
        for action in (
            "staff_member_role_assigned",
            "staff_task_created",
            "staff_task_status_updated",
            "staff_research_project_created",
            "staff_research_project_updated",
        ):
            self.assertIn(action, sql_constants[0])

    def test_staff_record_requires_active_user_account(self):
        self.assertIn("get_staff_record", self.functions)
        definition = self.functions["get_staff_record"][-1]
        sql_literals = [
            node.value.lower()
            for node in ast.walk(definition)
            if isinstance(node, ast.Constant)
            and isinstance(node.value, str)
        ]
        self.assertIn("users.active = 1", " ".join(sql_literals))

    def test_private_vault_recovery_checks_database_update(self):
        definition = self.functions.get("recover_private_vault", [])
        self.assertEqual(len(definition), 1)
        update_assignments = [
            node for node in ast.walk(definition[0])
            if isinstance(node, ast.Assign)
            and isinstance(node.value, ast.Call)
            and isinstance(node.value.func, ast.Name)
            and node.value.func.id == "rotate_private_vault_credentials"
            and any(
                isinstance(target, ast.Name) and target.id == "updated"
                for target in node.targets
            )
        ]
        self.assertTrue(update_assignments)
        failure_guards = [
            node for node in ast.walk(definition[0])
            if isinstance(node, ast.If)
            and isinstance(node.test, ast.UnaryOp)
            and isinstance(node.test.op, ast.Not)
            and isinstance(node.test.operand, ast.Name)
            and node.test.operand.id == "updated"
            and any(isinstance(child, ast.Return) for child in ast.walk(node))
        ]
        self.assertTrue(failure_guards, "Recovery must not report success when the PIN update fails")

    def test_clear_private_session_removes_master_key(self):
        definition = self.functions.get("clear_private_session", [])
        self.assertEqual(len(definition), 1)
        deletes = [
            node for node in ast.walk(definition[0])
            if isinstance(node, ast.Delete)
            for target in node.targets
            if isinstance(target, ast.Subscript)
            and isinstance(target.value, ast.Attribute)
            and target.value.attr == "session_state"
            and isinstance(target.slice, ast.Constant)
            and target.slice.value == "private_master_key"
        ]
        self.assertTrue(deletes, "Locking the vault must remove its in-session master key")

    def test_require_login_clears_private_session_when_account_is_inactive(self):
        self.assertIn("require_login", self.functions)
        definition = self.functions["require_login"][-1]
        calls = [
            node for node in ast.walk(definition)
            if isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
        ]
        call_names = {node.func.id for node in calls}
        self.assertIn(
            "is_main_account_active",
            call_names,
            "require_login must revalidate the account against the database",
        )
        self.assertIn(
            "clear_account_scoped_session_data",
            call_names,
            "inactive accounts must have all account-scoped session data cleared",
        )
        cleared_keys = set()
        for node in ast.walk(definition):
            if not isinstance(node, ast.Assign):
                continue
            for target in node.targets:
                if (
                    isinstance(target, ast.Attribute)
                    and isinstance(target.value, ast.Attribute)
                    and target.value.attr == "session_state"
                ):
                    cleared_keys.add(target.attr)
                elif (
                    isinstance(target, ast.Subscript)
                    and isinstance(target.value, ast.Attribute)
                    and target.value.attr == "session_state"
                    and isinstance(target.slice, ast.Constant)
                    and isinstance(target.slice.value, str)
                ):
                    cleared_keys.add(target.slice.value)
        self.assertTrue(
            {"authenticated", "user", "user_id"}.issubset(cleared_keys),
            "inactive account revalidation must clear authentication identity",
        )

    def test_current_user_revalidates_active_account(self):
        self.assertIn("current_user", self.functions)
        definition = self.functions["current_user"][-1]
        calls = [
            node for node in ast.walk(definition)
            if isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id == "require_login"
        ]
        self.assertTrue(calls, "current_user must revalidate the active account")



    def test_patient_consent_centre_revalidates_login_before_rendering(self):
        self.assertIn("page_patient_consent_centre", self.functions)
        definition = self.functions["page_patient_consent_centre"][-1]
        self.assertTrue(definition.body)
        first = definition.body[0]
        self.assertIsInstance(first, ast.If)
        self.assertIsInstance(first.test, ast.UnaryOp)
        self.assertIsInstance(first.test.operand, ast.Call)
        self.assertIsInstance(first.test.operand.func, ast.Name)
        self.assertEqual(first.test.operand.func.id, "require_login")
        self.assertTrue(any(
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id == "current_user"
            for node in ast.walk(definition)
        ))


    def test_current_user_session_id_cannot_be_overridden_by_cached_user(self):
        definition = self.functions["current_user"][-1]
        assignments = [
            node for node in ast.walk(definition)
            if isinstance(node, ast.Assign)
            and any(
                isinstance(target, ast.Subscript)
                and isinstance(target.value, ast.Name)
                and target.value.id == "user"
                and isinstance(target.slice, ast.Constant)
                and target.slice.value == "id"
                for target in node.targets
            )
            and isinstance(node.value, ast.Attribute)
            and node.value.attr == "user_id"
            and isinstance(node.value.value, ast.Attribute)
            and node.value.value.attr == "session_state"
        ]
        self.assertTrue(
            assignments,
            "current_user must overwrite cached user ID with authenticated session ID",
        )

    def test_patient_consent_centre_uses_verified_session_identity_for_professional_views(self):
        definition = self.functions["page_patient_consent_centre"][-1]
        calls = [
            node for node in ast.walk(definition)
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
        ]
        names = {node.func.id for node in calls}
        self.assertIn("is_verified_professional", names)
        self.assertIn("render_professional_consent_view", names)
        self.assertIn("render_professional_recovery_sharing", names)
        verified_calls = [
            node for node in calls if node.func.id == "is_verified_professional"
        ]
        self.assertTrue(verified_calls)
        self.assertTrue(any(
            isinstance(node, ast.Attribute)
            and node.attr == "get"
            and isinstance(node.value, ast.Name)
            and node.value.id == "user"
            for node in ast.walk(verified_calls[0])
        ))

    def test_consent_and_recovery_sharing_ui_derive_actor_from_supplied_user(self):
        for path, function_names in (
            ("modules/patient_consent.py", ("render_patient_consent", "render_professional_consent_view")),
            ("modules/recovery_share_invites.py", ("render_patient_recovery_share_invites", "render_professional_recovery_sharing")),
        ):
            source = Path(__file__).resolve().parents[1].joinpath(path)
            tree = ast.parse(source.read_text(encoding="utf-8"))
            functions = {
                node.name: node for node in ast.walk(tree)
                if isinstance(node, ast.FunctionDef)
            }
            for name in function_names:
                self.assertIn(name, functions)
                definition = functions[name]
                self.assertIn("user", [arg.arg for arg in definition.args.args])
                actor_assignments = [
                    node for node in ast.walk(definition)
                    if isinstance(node, ast.Assign)
                    and any(
                        isinstance(target, ast.Name)
                        and target.id in ("patient_id", "professional_id")
                        for target in node.targets
                    )
                ]
                self.assertTrue(actor_assignments, f"{name} must derive actor ID from user")
                self.assertTrue(any(
                    isinstance(node, ast.Call)
                    and isinstance(node.func, ast.Attribute)
                    and node.func.attr == "get"
                    and isinstance(node.func.value, ast.Name)
                    and node.func.value.id == "user"
                    for assignment in actor_assignments
                    for node in ast.walk(assignment)
                ), f"{name} must not accept an actor ID from form input")


    def test_account_page_stops_when_session_revalidation_returns_none(self):
        definition = self.functions["page_account"][-1]
        user_assignments = [
            node for node in ast.walk(definition)
            if isinstance(node, ast.Assign)
            and any(
                isinstance(target, ast.Name) and target.id == "user"
                for target in node.targets
            )
            and isinstance(node.value, ast.Call)
            and isinstance(node.value.func, ast.Name)
            and node.value.func.id == "current_user"
        ]
        self.assertTrue(user_assignments, "Account page must use revalidated current_user()")
        guards = [
            node for node in ast.walk(definition)
            if isinstance(node, ast.If)
            and isinstance(node.test, ast.Compare)
            and isinstance(node.test.left, ast.Name)
            and node.test.left.id == "user"
            and any(
                isinstance(value, ast.Constant) and value.value is None
                for value in node.test.comparators
            )
        ]
        self.assertTrue(guards, "Account page must guard a failed session revalidation")
        self.assertTrue(any(
            any(isinstance(child, ast.Return) for child in ast.walk(guard))
            for guard in guards
        ), "Account page must return immediately for an invalid session")


if __name__ == "__main__":
    unittest.main()
