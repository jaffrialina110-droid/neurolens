"""Runtime authorization tests for staff task and research-project operations."""
import ast
import unittest
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
APP_SOURCE = (ROOT / "app.py").read_text(encoding="utf-8")
FUNCTIONS = {
    "require_login", "get_staff_record", "get_staff_role", "staff_has_permission",
    "create_staff_task", "get_staff_tasks", "update_staff_task",
    "delete_staff_task", "get_staff_projects", "create_research_project",
    "update_research_project", "delete_research_project",
    "get_staff_directory",
}


def load_production_helpers(namespace):
    tree = ast.parse(APP_SOURCE, filename="app.py")
    selected = []
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(
            isinstance(target, ast.Name) and target.id == "STAFF_ROLES"
            for target in node.targets
        ):
            selected.append(node)
        elif isinstance(node, ast.FunctionDef) and node.name in FUNCTIONS:
            selected.append(node)
    found = {
        node.name for node in selected if isinstance(node, ast.FunctionDef)
    }
    if found != FUNCTIONS:
        raise AssertionError(f"Missing functions: {FUNCTIONS - found}")
    module = ast.Module(body=selected, type_ignores=[])
    ast.fix_missing_locations(module)
    exec(compile(module, "app.py", "exec"), namespace)


class StaffAuthorizationRuntimeTests(unittest.TestCase):
    def setUp(self):
        self.calls = []
        self.rows = []
        self.session_valid = True
        self.roles = {
            "admin-A": "Admin",
            "researcher-A": "Researcher",
            "moderator-A": "Moderator",
            "support-A": "Support Staff",
            "staff-B": "Researcher",
        }
        self.staff_status = {user_id: "active" for user_id in self.roles}
        self.session = SimpleNamespace(session_state={"authenticated": True, "user_id": "admin-A", "user": {"id": "admin-A"}})

        def execute(query, values=()):
            self.calls.append(("write", " ".join(query.split()), values))
            return True

        def fetch_all(query, values=()):
            self.calls.append(("read", " ".join(query.split()), values))
            return list(self.rows)

        def fetch_one(query, values=()):
            self.calls.append(("one", " ".join(query.split()), values))
            if "FROM staff_members" in query:
                uid = values[0]
                role = self.roles.get(uid)
                status = self.staff_status.get(uid)
                return {"user_id": uid, "role": role, "status": status} if role and status == "active" else None
            return {"id": values[0]} if values and values[0] in self.roles else None

        self.namespace = {
            "st": self.session,
            "datetime": datetime,
            "db_execute": execute,
            "db_fetch_all": fetch_all,
            "db_fetch_one": fetch_one,
            "initialize_staff_tables": lambda: None,
        }
        load_production_helpers(self.namespace)
        self.namespace["require_login"] = lambda: self.session_valid

    def login(self, user_id):
        self.session.session_state.update({"authenticated": True, "user_id": user_id, "user": {"id": user_id}})

    def test_only_admin_has_management_permissions(self):
        roles = self.namespace["STAFF_ROLES"]
        for permission in ("manage_tasks", "manage_projects"):
            self.assertIn(permission, roles["Admin"])
            for role in ("Researcher", "Moderator", "Support Staff"):
                self.assertNotIn(permission, roles[role])

    def test_stale_user_object_without_authenticated_session_has_no_permissions(self):
        self.session.session_state["authenticated"] = False
        self.assertFalse(self.namespace["staff_has_permission"]("admin-A", "manage_tasks"))
        self.assertFalse(self.namespace["get_staff_tasks"]("admin-A"))
        self.assertFalse(self.calls)

    def test_staff_record_lookup_rejects_unauthenticated_session_before_database(self):
        self.session_valid = False
        self.assertIsNone(self.namespace["get_staff_record"]("admin-A"))
        self.assertFalse(self.calls)

    def test_mismatched_session_user_id_has_no_permissions_or_task_reads(self):
        self.session.session_state["user_id"] = "staff-B"
        self.assertFalse(self.namespace["staff_has_permission"]("admin-A", "manage_tasks"))
        self.assertFalse(self.namespace["get_staff_tasks"]("admin-A"))
        self.assertFalse(self.calls)

    def test_inactive_staff_record_revokes_persisted_role_and_permissions(self):
        self.login("researcher-A")
        self.staff_status["researcher-A"] = "inactive"
        self.assertIsNone(self.namespace["get_staff_role"]("researcher-A"))
        self.assertFalse(self.namespace["staff_has_permission"]("researcher-A", "view_tasks"))
        self.assertEqual(self.namespace["get_staff_tasks"]("researcher-A"), [])
        self.assertFalse(any(call[0] == "read" for call in self.calls if "FROM staff_tasks" in call[1]))

    def test_staff_permissions_revalidate_revoked_login_session(self):
        self.login("researcher-A")
        self.session_valid = False
        self.assertFalse(self.namespace["staff_has_permission"]("researcher-A", "view_tasks"))
        self.assertEqual(self.namespace["get_staff_tasks"]("researcher-A"), [])
        self.assertFalse(self.calls)

    def test_researcher_cannot_create_task(self):
        self.login("researcher-A")
        self.assertFalse(self.namespace["create_staff_task"](
            "Task", "", "General", "staff-B", "researcher-A"
        ))
        self.assertFalse(any(call[0] == "write" for call in self.calls))

    def test_creator_cannot_impersonate_admin_to_create_task(self):
        self.login("researcher-A")
        self.assertFalse(self.namespace["create_staff_task"](
            "Task", "", "General", "staff-B", "admin-A"
        ))
        self.assertFalse(self.calls)

    def test_admin_can_create_task_for_active_staff(self):
        self.login("admin-A")
        self.assertTrue(self.namespace["create_staff_task"](
            "Task", "Description", "Research", "staff-B", "admin-A"
        ))
        write = [call for call in self.calls if call[0] == "write"]
        self.assertEqual(len(write), 1)
        self.assertIn("INSERT INTO staff_tasks", write[0][1])
        self.assertEqual(write[0][2][3:5], ("staff-B", "admin-A"))

    def test_admin_cannot_assign_task_to_non_staff_account(self):
        self.login("admin-A")
        self.assertFalse(self.namespace["create_staff_task"](
            "Task", "", "General", "ordinary-user", "admin-A"
        ))
        self.assertFalse(any(call[0] == "write" for call in self.calls))

    def test_task_list_requires_explicit_view_tasks_permission(self):
        self.login("researcher-A")
        self.namespace["STAFF_ROLES"]["Researcher"].remove("view_tasks")
        self.assertEqual(self.namespace["get_staff_tasks"]("researcher-A"), [])
        self.assertFalse(any(call[0] == "read" for call in self.calls))

    def test_stale_session_cannot_update_or_delete_tasks_or_projects(self):
        self.login("admin-A")
        self.session.session_state["authenticated"] = False
        self.assertFalse(self.namespace["update_staff_task"](
            4, "Completed", "admin-A"
        ))
        self.assertFalse(self.namespace["delete_staff_task"](4, "admin-A"))
        self.assertFalse(self.namespace["create_research_project"](
            "Project", "", "Planning", "admin-A"
        ))
        self.assertFalse(self.namespace["update_research_project"](
            2, "Project", "", "Active", "admin-A"
        ))
        self.assertFalse(self.namespace["delete_research_project"](2, "admin-A"))
        self.assertFalse(any(call[0] == "write" for call in self.calls))

    def test_researcher_task_list_is_assignee_scoped_even_if_role_spoofed(self):
        self.login("researcher-A")
        self.namespace["get_staff_tasks"]("researcher-A", role="Admin")
        reads = [call for call in self.calls if call[0] == "read"]
        self.assertEqual(len(reads), 1)
        self.assertIn("WHERE assigned_to = ?", reads[0][1])
        self.assertEqual(reads[0][2], ("researcher-A",))

    def test_non_admin_update_query_is_assignee_scoped_even_if_role_is_spoofed(self):
        self.login("researcher-A")
        self.assertTrue(self.namespace["update_staff_task"](
            9, "Completed", "researcher-A", role="Admin"
        ))
        write = [call for call in self.calls if call[0] == "write"][-1]
        self.assertIn("AND assigned_to = ?", write[1])
        self.assertEqual(write[2][-1], "researcher-A")

    def test_non_admin_cannot_delete_task(self):
        self.login("moderator-A")
        self.assertFalse(self.namespace["delete_staff_task"](9, "moderator-A"))
        self.assertFalse(any(call[0] == "write" for call in self.calls))

    def test_admin_can_delete_task(self):
        self.login("admin-A")
        self.assertTrue(self.namespace["delete_staff_task"](9, "admin-A"))
        self.assertIn("DELETE FROM staff_tasks", self.calls[-1][1])

    def test_only_admin_can_create_project(self):
        self.login("researcher-A")
        self.assertFalse(self.namespace["create_research_project"](
            "Project", "", "Planning", "researcher-A"
        ))
        self.assertFalse(any(call[0] == "write" for call in self.calls))
        self.login("admin-A")
        self.assertTrue(self.namespace["create_research_project"](
            "Project", "Description", "Planning", "admin-A"
        ))
        self.assertIn("INSERT INTO research_projects", self.calls[-1][1])
        self.assertEqual(self.calls[-1][2][3], "admin-A")

    def test_only_admin_can_update_or_delete_project(self):
        self.login("support-A")
        self.assertFalse(self.namespace["update_research_project"](
            3, "Changed", "", "Active", "support-A"
        ))
        self.assertFalse(self.namespace["delete_research_project"](3, "support-A"))
        self.assertFalse(any(call[0] == "write" for call in self.calls))
        self.login("admin-A")
        self.assertTrue(self.namespace["update_research_project"](
            3, "Changed", "", "Active", "admin-A"
        ))
        self.assertTrue(self.namespace["delete_research_project"](3, "admin-A"))

    def test_project_management_rejects_session_identity_spoofing(self):
        self.login("researcher-A")
        self.assertFalse(self.namespace["create_research_project"](
            "Project", "", "Planning", "admin-A"
        ))
        self.assertFalse(self.namespace["update_research_project"](
            1, "Project", "", "Planning", "admin-A"
        ))
        self.assertFalse(self.namespace["delete_research_project"](1, "admin-A"))
        self.assertFalse(any(call[0] == "write" for call in self.calls))

    def test_moderator_and_support_cannot_view_projects(self):
        for user_id in ("moderator-A", "support-A"):
            self.login(user_id)
            self.assertIsNone(self.namespace["get_staff_projects"](user_id))
        self.assertFalse(any(call[0] == "read" for call in self.calls))

    def test_team_directory_is_permission_gated_and_session_scoped(self):
        self.login("researcher-A")
        self.assertEqual(self.namespace["get_staff_directory"]("researcher-A"), [])
        self.assertFalse(any(call[0] == "read" for call in self.calls))
        self.login("admin-A")
        self.namespace["get_staff_directory"]("admin-A")
        reads = [call for call in self.calls if call[0] == "read"]
        self.assertEqual(len(reads), 1)
        self.assertIn("FROM staff_members", reads[0][1])

if __name__ == "__main__":
    unittest.main()
