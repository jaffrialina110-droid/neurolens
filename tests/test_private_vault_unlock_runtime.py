"""Runtime tests for private-vault PIN unlock session handling."""

import ast
import base64
from datetime import datetime
from pathlib import Path
import unittest


class SessionState:
    def __init__(self, **values):
        self.__dict__.update(values)

    def __contains__(self, key):
        return key in self.__dict__

    def __delitem__(self, key):
        del self.__dict__[key]


class SuccessfulFernet:
    def __init__(self, key):
        self.key = key

    def decrypt(self, wrapped):
        return b"master-key"


class FailingFernet:
    def __init__(self, key):
        self.key = key

    def decrypt(self, wrapped):
        raise ValueError("wrapped key cannot be decrypted")


class PrivateVaultUnlockRuntimeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        app_path = Path(__file__).resolve().parents[1] / "app.py"
        tree = ast.parse(app_path.read_text(encoding="utf-8"))
        wanted = {"clear_private_session", "unlock_private_vault"}
        definitions = [
            node for node in tree.body
            if isinstance(node, ast.FunctionDef) and node.name in wanted
        ]
        found = {node.name for node in definitions}
        if found != wanted:
            raise AssertionError(
                f"Missing production helpers: {sorted(wanted - found)}"
            )
        module = ast.Module(body=definitions, type_ignores=[])
        ast.fix_missing_locations(module)
        cls.code = compile(module, str(app_path), "exec")

    def setUp(self):
        self.events = []
        self.namespace = {
            "st": type("StreamlitStub", (), {})(),
            "require_login": lambda: True,
            "Fernet": SuccessfulFernet,
            "private_vault_attempts_blocked": lambda: False,
            "db_fetch_one": lambda query, values: {
                "pin_salt": "salt",
                "pin_hash": "hash",
                "pin_wrapped_key": "wrapped",
            },
            "verify_secret": lambda *args: True,
            "record_private_vault_failure": lambda: (
                self.events.append("failure") or False
            ),
            "derive_encryption_key": lambda *args: b"derived-key",
            "base64": base64,
            "datetime": datetime,
            "reset_private_vault_attempts": lambda: (
                self.events.append("reset") or True
            ),
            "create_audit_log": lambda *args: (self.events.append("audit") or True),
        }
        self.namespace["st"].session_state = SessionState(
            user_id="user-a",
            private_unlocked=True,
            private_last_activity=datetime.now(),
            private_master_key="stale-master-key",
        )
        self.namespace["st"].error = lambda message: self.events.append(
            ("error", message)
        )
        exec(self.code, self.namespace)
        self.unlock = self.namespace["unlock_private_vault"]
        self.state = self.namespace["st"].session_state

    def test_wrong_pin_clears_any_previously_loaded_master_key(self):
        self.namespace["verify_secret"] = lambda *args: False

        self.assertFalse(self.unlock("wrong-pin"))
        self.assertFalse(self.state.private_unlocked)
        self.assertFalse(hasattr(self.state, "private_master_key"))
        self.assertIn("failure", self.events)

    def test_wrapped_key_decryption_failure_does_not_restore_master_key(self):
        self.namespace["Fernet"] = FailingFernet

        self.assertFalse(self.unlock("correct-pin"))
        self.assertFalse(self.state.private_unlocked)
        self.assertFalse(hasattr(self.state, "private_master_key"))
        self.assertIn("failure", self.events)
        self.assertNotIn("audit", self.events)

    def test_wrapped_key_failure_uses_lockout_message_at_threshold(self):
        self.namespace["Fernet"] = FailingFernet
        self.namespace["record_private_vault_failure"] = lambda: (
            self.events.append("failure") or True
        )

        self.assertFalse(self.unlock("correct-pin"))
        self.assertIn("failure", self.events)
        self.assertTrue(
            any(
                isinstance(event, tuple)
                and "wait before trying again" in event[1]
                for event in self.events
            )
        )
        self.assertFalse(hasattr(self.state, "private_master_key"))

    def test_successful_unlock_sets_only_decrypted_master_key(self):
        self.assertTrue(self.unlock("correct-pin"))
        self.assertTrue(self.state.private_unlocked)
        self.assertEqual(
            self.state.private_master_key,
            base64.urlsafe_b64encode(b"master-key").decode("utf-8"),
        )
        self.assertIn("reset", self.events)
        self.assertIn("audit", self.events)

    def test_reset_failure_does_not_expose_master_key(self):
        self.namespace["reset_private_vault_attempts"] = lambda: (
            self.events.append("reset_failed") or False
        )

        self.assertFalse(self.unlock("correct-pin"))
        self.assertFalse(self.state.private_unlocked)
        self.assertFalse(hasattr(self.state, "private_master_key"))
        self.assertIn("reset_failed", self.events)
        self.assertNotIn("audit", self.events)

    def test_audit_failure_does_not_expose_master_key(self):
        self.namespace["create_audit_log"] = lambda *args: (
            self.events.append("audit_failed") or False
        )

        self.assertFalse(self.unlock("correct-pin"))
        self.assertFalse(self.state.private_unlocked)
        self.assertFalse(hasattr(self.state, "private_master_key"))
        self.assertIn("reset", self.events)
        self.assertIn("audit_failed", self.events)


if __name__ == "__main__":
    unittest.main()
