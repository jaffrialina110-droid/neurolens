"""Runtime privacy-boundary tests for Owner and Staff data helpers.

These tests execute the production helper functions extracted from app.py with
database spies, proving rejected private-table requests do not reach SQLite
and Staff reads remain scoped to the authenticated account.
"""
import ast
import secrets
import sqlite3
import unittest
from pathlib import Path
from types import SimpleNamespace


ROOT = Path(__file__).resolve().parents[1]
APP_SOURCE = (ROOT / "app.py").read_text(encoding="utf-8")


def extract_functions(names):
    tree = ast.parse(APP_SOURCE, filename="app.py")
    selected = [
        node for node in tree.body
        if isinstance(node, ast.FunctionDef) and node.name in names
    ]
    found = {node.name for node in selected}
    if found != set(names):
        raise AssertionError(f"Missing production functions: {set(names) - found}")
    module = ast.Module(body=selected, type_ignores=[])
    ast.fix_missing_locations(module)
    return compile(module, "app.py", "exec")


class OwnerPrivateDataBoundaryRuntimeTests(unittest.TestCase):
    def setUp(self):
        self.database_reads = []
        self.authorization = {"login": True, "owner": True}
        self.namespace = {
            "db_fetch_all": lambda query, values=(): (
                self.database_reads.append((query, values)) or [{"total": 7}]
            ),
            "require_login": lambda: self.authorization["login"],
            "is_neurolens_owner": lambda: self.authorization["owner"],
        }
        exec(
            extract_functions(("owner_safe_count", "owner_recent_records")),
            self.namespace,
        )

    def test_owner_count_rejects_unauthenticated_access_before_database_read(self):
        self.authorization["login"] = False
        self.assertEqual(self.namespace["owner_safe_count"]("users"), 0)
        self.assertEqual(self.database_reads, [])

    def test_owner_count_rejects_non_owner_access_before_database_read(self):
        self.authorization["owner"] = False
        self.assertEqual(self.namespace["owner_safe_count"]("users"), 0)
        self.assertEqual(self.database_reads, [])

    def test_owner_records_reject_unauthenticated_access_before_database_read(self):
        self.authorization["login"] = False
        self.assertEqual(self.namespace["owner_recent_records"]("users", 10), [])
        self.assertEqual(self.database_reads, [])

    def test_owner_records_reject_non_owner_access_before_database_read(self):
        self.authorization["owner"] = False
        self.assertEqual(self.namespace["owner_recent_records"]("users", 10), [])
        self.assertEqual(self.database_reads, [])

    def test_owner_count_rejects_private_tables_before_database_access(self):
        private_tables = (
            "journal_entries",
            "journal_vault",
            "personal_healing_entries",
            "private_vault_lockouts",
            "healing_checkins",
            "healing_reflections",
            "private_ask_ayna_messages",
            "private_ask_ayna_conversations",
        )
        for table in private_tables:
            with self.subTest(table=table):
                self.assertEqual(self.namespace["owner_safe_count"](table), 0)
        self.assertEqual(self.database_reads, [])

    def test_owner_recent_records_rejects_private_tables_before_database_access(self):
        private_views = (
            "journal_entries",
            "journal_vault",
            "personal_healing_entries",
            "private_vault_lockouts",
            "healing_checkins",
            "healing_reflections",
            "private_journal",
            "private_ask_ayna_messages",
            "private_ask_ayna_conversations",
        )
        for view in private_views:
            with self.subTest(view=view):
                self.assertEqual(self.namespace["owner_recent_records"](view), [])
        self.assertEqual(self.database_reads, [])

    def test_owner_ai_activity_query_reads_metadata_not_message_content(self):
        result = self.namespace["owner_recent_records"]("ai_usage", 10)
        self.assertEqual(result, [{"total": 7}])
        self.assertEqual(len(self.database_reads), 1)
        query, values = self.database_reads[0]
        normalized = " ".join(query.lower().split())
        self.assertIn("select conversation_id, role, created_at", normalized)
        self.assertNotIn(" content", normalized)
        self.assertNotIn("journal", normalized)
        self.assertEqual(values, (10,))

    def test_owner_rejects_unbounded_or_malformed_record_limits_without_reading(self):
        for limit in (0, -1, 101, True, 10.0, "10"):
            with self.subTest(limit=limit):
                self.assertEqual(
                    self.namespace["owner_recent_records"]("audit", limit),
                    [],
                )
        self.assertEqual(self.database_reads, [])


class StaffPrivateDataBoundaryRuntimeTests(unittest.TestCase):
    def setUp(self):
        self.database_reads = []
        self.initializations = []
        self.session = SimpleNamespace(
            session_state={"authenticated": True, "user_id": "staff-A", "user": {"id": "staff-A"}}
        )

        def db_fetch_all(query, values=()):
            self.database_reads.append((query, values))
            return [{"id": 1, "title": "Synthetic task"}]

        self.namespace = {
            "st": self.session,
            "require_login": lambda: True,
            "STAFF_ROLES": {
                "Admin": ["view_staff", "manage_staff", "view_tasks",
                          "create_tasks", "update_tasks", "view_projects"],
                "Researcher": ["view_tasks", "update_tasks", "view_projects"],
                "Moderator": ["view_tasks", "update_tasks"],
                "Support Staff": ["view_tasks", "update_tasks"],
            },
            "get_staff_role": lambda user_id: (
                "Researcher" if user_id == "staff-A" else None
            ),
            "initialize_staff_tables": lambda: self.initializations.append(True),
            "db_fetch_all": db_fetch_all,
        }
        exec(
            extract_functions((
                "staff_has_permission",
                "get_staff_tasks",
                "get_staff_projects",
            )),
            self.namespace,
        )

    def test_staff_task_query_reads_only_assigned_workspace_tasks(self):
        tasks = self.namespace["get_staff_tasks"]("staff-A", role="Admin")
        self.assertEqual(len(tasks), 1)
        self.assertEqual(len(self.database_reads), 1)
        query, values = self.database_reads[0]
        normalized = " ".join(query.lower().split())
        self.assertIn("from staff_tasks", normalized)
        self.assertIn("where assigned_to = ?", normalized)
        self.assertNotIn("journal_entries", normalized)
        self.assertNotIn("journal_vault", normalized)
        self.assertNotIn("healing_reflections", normalized)
        self.assertNotIn("ai_messages", normalized)
        self.assertNotIn("private_ask_ayna_messages", normalized)
        self.assertNotIn("private_ask_ayna_conversations", normalized)
        self.assertEqual(values, ("staff-A",))

    def test_staff_cannot_read_another_accounts_tasks(self):
        self.assertEqual(self.namespace["get_staff_tasks"]("staff-B"), [])
        self.assertEqual(self.database_reads, [])
        self.assertEqual(self.initializations, [])

    def test_staff_cannot_read_projects_for_another_account(self):
        self.session.session_state["user"] = {"id": "staff-A"}
        self.assertIsNone(self.namespace["get_staff_projects"]("staff-B"))
        self.assertEqual(self.database_reads, [])
        self.assertEqual(self.initializations, [])

    def test_project_access_requires_authenticated_staff_permission(self):
        projects = self.namespace["get_staff_projects"]("staff-A")
        self.assertEqual(len(projects), 1)
        self.assertEqual(len(self.database_reads), 1)
        query, _values = self.database_reads[0]
        normalized = " ".join(query.lower().split())
        self.assertIn("from research_projects", normalized)
        self.assertNotIn("journal", normalized)
        self.assertNotIn("private_ask_ayna", normalized)
        self.assertNotIn("private", normalized)

    def test_staff_permission_probe_cannot_target_another_account(self):
        self.assertFalse(
            self.namespace["staff_has_permission"]("staff-B", "view_projects")
        )
        self.assertEqual(self.database_reads, [])
        self.assertEqual(self.initializations, [])



class StaffRoleAuditRuntimeTests(unittest.TestCase):
    class FakeConnection:
        def __init__(self, staff=None, fail_audit=False):
            self.users = {"staff-A"}
            self.staff = dict(staff or {})
            self.events = []
            self.fail_audit = fail_audit
            self._staff_before = dict(self.staff)
            self._events_before = list(self.events)
            self.committed = False
            self.rolled_back = False
            self.closed = False

        class Cursor:
            def __init__(self, row=None):
                self.row = row

            def fetchone(self):
                return self.row

        def execute(self, query, values=()):
            normalized = " ".join(query.lower().split())
            if "select id from users" in normalized:
                return self.Cursor((values[0],) if values[0] in self.users else None)
            if "select role, status from staff_members" in normalized:
                row = self.staff.get(values[0])
                return self.Cursor((row["role"], row["status"]) if row else None)
            if "insert into staff_members" in normalized:
                user_id, role, _created = values
                self.staff[user_id] = {"role": role, "status": "active"}
                return self.Cursor()
            if "update staff_members" in normalized:
                user_id = values[0]
                if user_id in self.staff and self.staff[user_id]["status"] == "active":
                    self.staff[user_id]["status"] = "inactive"
                return self.Cursor()
            if "insert into staff_role_audit_events" in normalized:
                if self.fail_audit:
                    raise sqlite3.IntegrityError("simulated audit insert failure")
                if "role_deactivated" in normalized:
                    event = (
                        values[0], values[1], values[2], "role_deactivated",
                        values[3], values[4], "active", "inactive", values[5],
                    )
                else:
                    event = (
                        values[0], values[1], values[2], values[3],
                        values[4], values[5], values[6], "active", values[7],
                    )
                self.events.append(event)
                return self.Cursor()
            raise AssertionError(f"Unexpected SQL: {query}")

        def commit(self):
            self.committed = True
            self._staff_before = dict(self.staff)
            self._events_before = list(self.events)

        def rollback(self):
            self.rolled_back = True
            self.staff = dict(self._staff_before)
            self.events = list(self._events_before)

        def close(self):
            self.closed = True

    def _load(self, connection, owner=True):
        calls = []
        session = SimpleNamespace(session_state={"user_id": "owner-A"})
        namespace = {
            "st": session,
            "require_login": lambda: True,
            "is_neurolens_owner": lambda: owner,
            "initialize_staff_tables": lambda: calls.append("schema"),
            "get_local_db": lambda: calls.append("connect") or connection,
            "sqlite3": sqlite3,
            "secrets": secrets,
            "datetime": __import__("datetime").datetime,
            "STAFF_ROLES": {"Admin": [], "Researcher": [], "Moderator": [], "Support Staff": []},
            "db_fetch_all": lambda query, values=(): calls.append(("history", query, values)) or [],
        }
        exec(
            extract_functions((
                "create_staff_member",
                "deactivate_staff_member",
                "get_staff_role_audit_events",
            )),
            namespace,
        )
        return namespace, calls

    def test_assignment_records_actor_target_action_and_commits_together(self):
        connection = self.FakeConnection()
        namespace, _calls = self._load(connection)
        self.assertTrue(namespace["create_staff_member"]("staff-A", "Researcher"))
        self.assertTrue(connection.committed)
        self.assertEqual(connection.events[0][1:4], ("owner-A", "staff-A", "role_assigned"))
        self.assertEqual(connection.events[0][4:8], (None, "Researcher", None, "active"))
        self.assertTrue(connection.closed)

    def test_role_change_records_previous_and_new_role(self):
        connection = self.FakeConnection({
            "staff-A": {"role": "Researcher", "status": "active"}
        })
        namespace, _calls = self._load(connection)
        self.assertTrue(namespace["create_staff_member"]("staff-A", "Admin"))
        self.assertEqual(connection.events[0][3:8], (
            "role_changed", "Researcher", "Admin", "active", "active"
        ))

    def test_deactivation_records_role_and_status_transition(self):
        connection = self.FakeConnection({
            "staff-A": {"role": "Moderator", "status": "active"}
        })
        namespace, _calls = self._load(connection)
        self.assertTrue(namespace["deactivate_staff_member"]("staff-A"))
        self.assertEqual(connection.staff["staff-A"]["status"], "inactive")
        self.assertEqual(connection.events[0][3:8], (
            "role_deactivated", "Moderator", "Moderator", "active", "inactive"
        ))
        self.assertTrue(connection.committed)

    def test_failed_audit_insert_rolls_back_staff_assignment(self):
        connection = self.FakeConnection(fail_audit=True)
        namespace, _calls = self._load(connection)
        self.assertFalse(namespace["create_staff_member"]("staff-A", "Researcher"))
        self.assertEqual(connection.staff, {})
        self.assertEqual(connection.events, [])
        self.assertTrue(connection.rolled_back)

    def test_non_owner_cannot_open_staff_audit_database_connection(self):
        connection = self.FakeConnection()
        namespace, calls = self._load(connection, owner=False)
        self.assertFalse(namespace["create_staff_member"]("staff-A", "Researcher"))
        self.assertEqual(calls, [])
        self.assertFalse(connection.committed)

    def test_audit_history_is_owner_only_and_limits_are_bounded(self):
        connection = self.FakeConnection()
        namespace, calls = self._load(connection, owner=False)
        self.assertEqual(namespace["get_staff_role_audit_events"](), [])
        self.assertEqual(namespace["get_staff_role_audit_events"](0), [])
        self.assertEqual(calls, [])



if __name__ == "__main__":
    unittest.main()


class OwnerStaffMutationBoundaryTests(unittest.TestCase):
    def setUp(self):
        self.authorization = {"login": True, "owner": True}
        self.database_calls = []
        self.connection = StaffRoleAuditRuntimeTests.FakeConnection()
        self.namespace = {
            "st": SimpleNamespace(session_state={"user_id": "owner-A"}),
            "require_login": lambda: self.authorization["login"],
            "is_neurolens_owner": lambda: self.authorization["owner"],
            "initialize_staff_tables": lambda: self.database_calls.append(("init",)),
            "get_local_db": lambda: self.database_calls.append(("connect",)) or self.connection,
            "sqlite3": sqlite3,
            "secrets": secrets,
            "datetime": __import__("datetime").datetime,
            "STAFF_ROLES": {"Admin": [], "Researcher": [], "Moderator": [], "Support Staff": []},
        }
        exec(
            extract_functions(("create_staff_member", "deactivate_staff_member")),
            self.namespace,
        )

    def test_stale_owner_session_cannot_create_staff_member(self):
        self.authorization["login"] = False
        self.assertFalse(self.namespace["create_staff_member"]("staff-A", "Researcher"))
        self.assertEqual(self.database_calls, [])

    def test_stale_owner_session_cannot_deactivate_staff_member(self):
        self.authorization["login"] = False
        self.assertFalse(self.namespace["deactivate_staff_member"]("staff-A"))
        self.assertEqual(self.database_calls, [])

    def test_non_owner_cannot_mutate_staff_members(self):
        self.authorization["owner"] = False
        self.assertFalse(self.namespace["create_staff_member"]("staff-A", "Researcher"))
        self.assertFalse(self.namespace["deactivate_staff_member"]("staff-A"))
        self.assertEqual(self.database_calls, [])

    def test_active_owner_can_create_staff_member(self):
        self.assertTrue(self.namespace["create_staff_member"]("staff-A", "Researcher"))
        self.assertTrue(self.connection.committed)
        self.assertEqual(self.connection.events[0][1:4], (
            "owner-A", "staff-A", "role_assigned"
        ))

    def test_active_owner_can_deactivate_staff_member(self):
        self.connection.staff["staff-A"] = {
            "role": "Researcher", "status": "active"
        }
        self.assertTrue(self.namespace["deactivate_staff_member"]("staff-A"))
        self.assertTrue(self.connection.committed)
        self.assertEqual(self.connection.events[0][3], "role_deactivated")


class OwnerControlCenterPageGuardTests(unittest.TestCase):
    def test_owner_page_revalidates_login_before_owner_check(self):
        calls = []
        session = SimpleNamespace(
            session_state={"user": {"id": "owner-A"}},
            title=lambda *args, **kwargs: None,
            caption=lambda *args, **kwargs: None,
            warning=lambda *args, **kwargs: calls.append("warning"),
            error=lambda *args, **kwargs: calls.append("error"),
        )
        namespace = {
            "st": session,
            "translate_text": lambda value, language=None: value,
            "ayna_active_language": lambda: "English",
            "require_login": lambda: calls.append("login") or False,
            "is_neurolens_owner": lambda: calls.append("owner") or True,
        }
        exec(extract_functions(("page_owner_control_center",)), namespace)
        namespace["page_owner_control_center"]()
        self.assertEqual(calls, ["login"])


class OwnerIdentityDatabaseAuthorityTests(unittest.TestCase):
    def setUp(self):
        self.login_valid = True
        self.db_calls = []
        self.session = SimpleNamespace(session_state={
            "authenticated": True,
            "user_id": "owner-A",
            "user": {"id": "owner-A", "email": "old-owner@example.test"},
        })
        self.account_email = "owner@example.test"
        self.namespace = {
            "st": self.session,
            "require_login": lambda: self.login_valid,
            "get_owner_email": lambda: "owner@example.test",
            "db_fetch_one": lambda query, values=(): (
                self.db_calls.append((query, values))
                or {"email": self.account_email}
            ),
        }
        exec(extract_functions(("is_neurolens_owner",)), self.namespace)

    def test_owner_check_uses_database_email_not_stale_session_email(self):
        self.assertTrue(self.namespace["is_neurolens_owner"]())
        self.assertEqual(len(self.db_calls), 1)
        query, values = self.db_calls[0]
        self.assertIn("SELECT email FROM users WHERE id = ?", query)
        self.assertEqual(values, ("owner-A",))

    def test_old_owner_email_in_session_cannot_override_database_email_change(self):
        self.account_email = "new-account-email@example.test"
        self.assertFalse(self.namespace["is_neurolens_owner"]())
        self.assertEqual(len(self.db_calls), 1)

    def test_invalid_login_blocks_owner_identity_lookup(self):
        self.login_valid = False
        self.assertFalse(self.namespace["is_neurolens_owner"]())
        self.assertEqual(self.db_calls, [])

    def test_missing_database_account_fails_closed(self):
        self.namespace["db_fetch_one"] = lambda query, values=(): None
        self.assertFalse(self.namespace["is_neurolens_owner"]())

    def test_missing_owner_email_fails_closed_before_account_lookup(self):
        self.namespace["get_owner_email"] = lambda: ""
        self.assertFalse(self.namespace["is_neurolens_owner"]())
        self.assertEqual(self.db_calls, [])



class OwnerStaffPageRuntimeDenialTests(unittest.TestCase):
    def _page_session(self, calls):
        return SimpleNamespace(
            session_state={
                "authenticated": True,
                "user_id": "staff-A",
                "user": {"id": "staff-A"},
            },
            title=lambda *args, **kwargs: calls.append("title"),
            caption=lambda *args, **kwargs: calls.append("caption"),
            error=lambda *args, **kwargs: calls.append("error"),
            warning=lambda *args, **kwargs: calls.append("warning"),
            success=lambda *args, **kwargs: calls.append("success"),
            info=lambda *args, **kwargs: calls.append("info"),
            tabs=lambda *args, **kwargs: calls.append("tabs"),
        )

    def test_non_owner_page_returns_before_metrics_or_data_tabs(self):
        calls = []
        namespace = {
            "st": self._page_session(calls),
            "translate_text": lambda value, language=None: value,
            "ayna_active_language": lambda: "English",
            "require_login": lambda: calls.append("login") or True,
            "is_neurolens_owner": lambda: calls.append("owner_check") or False,
            "owner_safe_count": lambda table: calls.append(("count", table)) or 0,
            "owner_recent_records": lambda table, limit=10: (
                calls.append(("records", table)) or []
            ),
        }
        exec(extract_functions(("page_owner_control_center",)), namespace)

        namespace["page_owner_control_center"]()

        self.assertEqual(
            calls,
            ["title", "caption", "login", "owner_check", "error"],
        )
        self.assertFalse(any(
            isinstance(call, tuple) and call[0] in {"count", "records"}
            for call in calls
        ))
        self.assertNotIn("tabs", calls)

    def test_unassigned_staff_page_returns_before_workspace_tabs_or_data_reads(self):
        calls = []
        namespace = {
            "st": self._page_session(calls),
            "translate_text": lambda value, language=None: value,
            "ayna_active_language": lambda: "English",
            "require_login": lambda: calls.append("login") or True,
            "initialize_staff_tables": lambda: calls.append("staff_init"),
            "is_neurolens_owner": lambda: False,
            "get_staff_role": lambda user_id: calls.append(("role", user_id)) or None,
            "get_staff_tasks": lambda *args: calls.append("tasks") or [],
            "get_staff_projects": lambda *args: calls.append("projects") or [],
            "staff_has_permission": lambda *args: calls.append("permission") or False,
        }
        exec(extract_functions(("page_staff_workspace",)), namespace)

        namespace["page_staff_workspace"]()

        self.assertEqual(
            calls,
            ["title", "caption", "login", "staff_init", ("role", "staff-A"), "error"],
        )
        self.assertNotIn("tabs", calls)
        self.assertNotIn("tasks", calls)
        self.assertNotIn("projects", calls)
        self.assertNotIn("permission", calls)



class StaffTaskMutationScopeRuntimeTests(unittest.TestCase):
    def setUp(self):
        self.calls = []
        self.session = SimpleNamespace(
            session_state={
                "authenticated": True,
                "user_id": "researcher-A",
                "user": {"id": "researcher-A"},
            }
        )
        self.role = "Researcher"
        self.namespace = {
            "st": self.session,
            "staff_has_permission": lambda user_id, permission: (
                user_id == "researcher-A"
                and permission in {"update_tasks", "view_tasks"}
            ),
            "get_staff_role": lambda user_id: (
                self.role if user_id == "researcher-A" else None
            ),
            "initialize_staff_tables": lambda: self.calls.append(("init",)),
            "db_execute": lambda query, values=(): (
                self.calls.append(("write", query, values)) or True
            ),
            "datetime": __import__("datetime").datetime,
        }
        exec(
            extract_functions(("update_staff_task", "delete_staff_task")),
            self.namespace,
        )

    def test_researcher_task_update_is_scoped_to_own_assigned_task(self):
        self.assertTrue(
            self.namespace["update_staff_task"](
                12, "Completed", "researcher-A", role="Admin"
            )
        )
        writes = [call for call in self.calls if call[0] == "write"]
        self.assertEqual(len(writes), 1)
        query, values = writes[0][1], writes[0][2]
        normalized = " ".join(query.lower().split())
        self.assertIn("where id = ? and assigned_to = ?", normalized)
        self.assertEqual(values[2:], (12, "researcher-A"))

    def test_caller_supplied_admin_role_does_not_grant_admin_task_scope(self):
        self.assertTrue(
            self.namespace["update_staff_task"](
                12, "Completed", "researcher-A", role="Admin"
            )
        )
        writes = [call for call in self.calls if call[0] == "write"]
        self.assertEqual(len(writes), 1)
        self.assertIn("assigned_to = ?", " ".join(writes[0][1].lower().split()))

    def test_researcher_cannot_delete_tasks_without_manage_permission(self):
        self.assertFalse(
            self.namespace["delete_staff_task"](12, "researcher-A")
        )
        self.assertEqual(self.calls, [])

    def test_task_mutations_reject_identity_impersonation(self):
        self.assertFalse(
            self.namespace["update_staff_task"](12, "Completed", "researcher-B")
        )
        self.assertFalse(
            self.namespace["delete_staff_task"](12, "researcher-B")
        )
        self.assertEqual(self.calls, [])


class OwnerCountIdentifierBoundaryTests(unittest.TestCase):
    def setUp(self):
        self.database_reads = []
        self.namespace = {
            "db_fetch_all": lambda query, values=(): (
                self.database_reads.append((query, values)) or [{"total": 3}]
            ),
            "require_login": lambda: True,
            "is_neurolens_owner": lambda: True,
        }
        exec(extract_functions(("owner_safe_count",)), self.namespace)

    def test_owner_count_rejects_malformed_or_unapproved_identifiers(self):
        rejected_identifiers = (
            "",
            "users; DROP TABLE users",
            "users WHERE 1=1",
            "sqlite_master",
            "personal_healing_entries",
            "ai_messages.content",
        )
        for identifier in rejected_identifiers:
            with self.subTest(identifier=identifier):
                self.assertEqual(self.namespace["owner_safe_count"](identifier), 0)
        self.assertEqual(self.database_reads, [])

    def test_owner_count_uses_only_the_fixed_table_allowlist(self):
        self.assertEqual(self.namespace["owner_safe_count"]("users"), 3)
        self.assertEqual(
            self.database_reads,
            [("SELECT COUNT(*) AS total FROM users", ())],
        )
