"""Guard tests ensuring the unfinished Staff Workspace cannot expose draft data."""
import ast
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SOURCE = (
    ROOT
    / "modules/modules/modules/modules/modules/modules/modules/modules/modules/modules/modules/modules/staff_workspace.py"
).read_text(encoding="utf-8")


class TrackingSession(dict):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.reads = []

    def get(self, key, default=None):
        self.reads.append(key)
        return super().get(key, default)


class FakeStreamlit:
    def __init__(self, session_state):
        self.session_state = session_state
        self.messages = []

    def title(self, *args, **kwargs):
        self.messages.append(("title", args))

    def caption(self, *args, **kwargs):
        self.messages.append(("caption", args))

    def warning(self, *args, **kwargs):
        self.messages.append(("warning", args))

    def error(self, *args, **kwargs):
        self.messages.append(("error", args))


def load_render():
    tree = ast.parse(SOURCE)
    render_node = next(
        node for node in tree.body
        if isinstance(node, ast.FunctionDef) and node.name == "render"
    )
    namespace = {
        "ROLES": ["Admin", "Researcher", "Moderator", "Support Staff"],
    }
    module = ast.Module(body=[render_node], type_ignores=[])
    ast.fix_missing_locations(module)
    exec(compile(module, "staff_workspace.py", "exec"), namespace)
    return namespace["render"]


class StaffWorkspaceDraftGuardTests(unittest.TestCase):
    def setUp(self):
        self.render = load_render()

    def test_unauthenticated_view_stops_before_reading_tasks_or_projects(self):
        session = TrackingSession()
        ui = FakeStreamlit(session)

        self.render(ui)

        self.assertEqual(session.reads, ["authenticated_staff"])
        self.assertIn(
            ("error", ("Please sign in through the main staff login system.",)),
            ui.messages,
        )
        warning_text = " ".join(
            str(args) for kind, args in ui.messages if kind == "warning"
        )
        self.assertIn("Draft module", warning_text)

    def test_malformed_staff_identity_stops_before_reading_workspace_data(self):
        session = TrackingSession({"authenticated_staff": "Admin"})
        ui = FakeStreamlit(session)

        self.render(ui)

        self.assertEqual(session.reads, ["authenticated_staff"])
        self.assertIn(
            ("error", ("Please sign in through the main staff login system.",)),
            ui.messages,
        )

    def test_unrecognized_role_stops_before_reading_workspace_data(self):
        session = TrackingSession({
            "authenticated_staff": {"name": "Synthetic Staff", "role": "Owner"}
        })
        ui = FakeStreamlit(session)

        self.render(ui)

        self.assertEqual(
            session.reads,
            ["authenticated_staff"],
        )
        self.assertIn(
            ("error", ("Your staff role is not recognized.",)),
            ui.messages,
        )


if __name__ == "__main__":
    unittest.main()
