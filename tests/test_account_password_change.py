import ast
import hashlib
import hmac
import sqlite3
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SOURCE = (ROOT / "app.py").read_text(encoding="utf-8")
TREE = ast.parse(SOURCE)


def extract_function(name, namespace):
    node = next(
        item for item in TREE.body
        if isinstance(item, ast.FunctionDef) and item.name == name
    )
    exec(compile(ast.Module(body=[node], type_ignores=[]), "app.py", "exec"), namespace)
    return namespace[name]


def make_hash(value, salt=None):
    salt = salt or b"t" * 32
    digest = hashlib.pbkdf2_hmac("sha256", value.encode("utf-8"), salt, 1000)
    return salt.hex(), digest.hex()


class Session(dict):
    __getattr__ = dict.__getitem__

    def __setattr__(self, key, value):
        self[key] = value


class AccountPasswordChangeTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.path = str(Path(self.temp_dir.name) / "accounts.sqlite3")
        salt, digest = make_hash("CurrentPass123")
        with sqlite3.connect(self.path) as connection:
            connection.execute("""
                CREATE TABLE users (
                    id TEXT PRIMARY KEY,
                    password_hash TEXT NOT NULL,
                    password_salt TEXT NOT NULL,
                    active INTEGER NOT NULL,
                    session_generation INTEGER NOT NULL DEFAULT 0
                )
            """)
            connection.execute(
                "INSERT INTO users (id, password_hash, password_salt, active) VALUES (?, ?, ?, ?)",
                ("user-1", digest, salt, 1),
            )

        self.session = Session({
            "authenticated": True,
            "user_id": "user-1",
            "user": {"id": "user-1"},
            "auth_session_id": "session-1",
            "private_unlocked": True,
            "private_master_key": "sensitive-key",
            "ai_messages": ["private conversation"],
            "healing_checkins": [{"reflection": "temporary private note"}],
            "healing_reflections": [{"answer": "temporary reflection"}],
            "photo_original": b"temporary-image",
        })
        self.audit = []
        self.function = extract_function(
            "change_account_password",
            {
                "require_login": lambda: True,
                "st": type("Streamlit", (), {"session_state": self.session})(),
                "get_local_db": self.connect,
                "verify_secret": extract_function(
                    "verify_secret", {"hash_secret": make_hash, "hmac": hmac}
                ),
                "hash_secret": make_hash,
                "valid_password": lambda value: (
                    type(value) is str
                    and len(value) >= 10
                    and any(c.isupper() for c in value)
                    and any(c.islower() for c in value)
                    and any(c.isdigit() for c in value)
                ),
                "sqlite3": sqlite3,
                "create_audit_log": lambda user_id, action: self.audit.append((user_id, action)),
                "clear_private_session": self.clear_private,
            },
        )
        self.function.__globals__["clear_account_scoped_session_data"] = extract_function(
            "clear_account_scoped_session_data",
            {"st": type("Streamlit", (), {"session_state": self.session})()},
        )

    def tearDown(self):
        self.temp_dir.cleanup()

    def connect(self):
        connection = sqlite3.connect(self.path)
        connection.row_factory = sqlite3.Row
        return connection

    def clear_private(self):
        self.session["private_unlocked"] = False
        self.session.pop("private_master_key", None)

    def stored_password_verifies(self, password):
        with self.connect() as connection:
            row = connection.execute(
                "SELECT password_hash, password_salt FROM users WHERE id = ?",
                ("user-1",),
            ).fetchone()
        return extract_function(
            "verify_secret", {"hash_secret": make_hash, "hmac": hmac}
        )(password, row["password_salt"], row["password_hash"])

    def test_successful_change_updates_hash_and_forces_fresh_login(self):
        changed, message = self.function(
            "CurrentPass123", "NewSecurePass456", "NewSecurePass456"
        )
        self.assertTrue(changed)
        self.assertIn("log in again", message)
        self.assertTrue(self.stored_password_verifies("NewSecurePass456"))
        self.assertFalse(self.stored_password_verifies("CurrentPass123"))
        self.assertFalse(self.session["authenticated"])
        self.assertIsNone(self.session["user"])
        self.assertIsNone(self.session["user_id"])
        self.assertNotIn("auth_session_id", self.session)
        self.assertNotIn("auth_session_generation", self.session)
        self.assertFalse(self.session["private_unlocked"])
        self.assertNotIn("private_master_key", self.session)
        self.assertEqual(self.session["ai_messages"], [])
        self.assertNotIn("healing_checkins", self.session)
        self.assertNotIn("healing_reflections", self.session)
        self.assertNotIn("photo_original", self.session)
        self.assertEqual(self.audit, [("user-1", "password_changed")])
        with self.connect() as connection:
            generation = connection.execute("SELECT session_generation FROM users WHERE id = ?", ("user-1",)).fetchone()[0]
        self.assertEqual(generation, 1)

    def test_audit_log_failure_still_revokes_session_and_clears_private_data(self):
        self.function.__globals__["create_audit_log"] = (
            lambda user_id, action: (_ for _ in ()).throw(RuntimeError("audit unavailable"))
        )

        changed, message = self.function(
            "CurrentPass123", "NewSecurePass456", "NewSecurePass456"
        )

        self.assertTrue(changed)
        self.assertIn("log in again", message)
        self.assertTrue(self.stored_password_verifies("NewSecurePass456"))
        self.assertFalse(self.session["authenticated"])
        self.assertIsNone(self.session["user"])
        self.assertIsNone(self.session["user_id"])
        self.assertNotIn("auth_session_id", self.session)
        self.assertFalse(self.session["private_unlocked"])
        self.assertNotIn("private_master_key", self.session)
        self.assertEqual(self.session["ai_messages"], [])
        self.assertNotIn("healing_checkins", self.session)
        self.assertNotIn("healing_reflections", self.session)
        self.assertNotIn("photo_original", self.session)

    def test_wrong_current_password_does_not_modify_account_or_session(self):
        changed, message = self.function(
            "WrongPass123", "NewSecurePass456", "NewSecurePass456"
        )
        self.assertFalse(changed)
        self.assertIn("incorrect", message.lower())
        self.assertTrue(self.stored_password_verifies("CurrentPass123"))
        self.assertTrue(self.session["authenticated"])
        self.assertEqual(self.audit, [])

    def test_weak_or_mismatched_new_password_is_rejected(self):
        for new_password, confirmation in (
            ("weak", "weak"),
            ("NewSecurePass456", "DifferentPass789"),
        ):
            with self.subTest(new_password=new_password):
                changed, _ = self.function(
                    "CurrentPass123", new_password, confirmation
                )
                self.assertFalse(changed)
        self.assertTrue(self.stored_password_verifies("CurrentPass123"))
        self.assertTrue(self.session["authenticated"])

    def test_new_password_must_differ_from_current_password(self):
        changed, message = self.function(
            "CurrentPass123", "CurrentPass123", "CurrentPass123"
        )
        self.assertFalse(changed)
        self.assertIn("different", message.lower())
        self.assertTrue(self.session["authenticated"])

    def test_inactive_account_cannot_change_password(self):
        with self.connect() as connection:
            connection.execute("UPDATE users SET active = 0 WHERE id = ?", ("user-1",))
        changed, _ = self.function(
            "CurrentPass123", "NewSecurePass456", "NewSecurePass456"
        )
        self.assertFalse(changed)
        self.assertTrue(self.session["authenticated"])
        self.assertEqual(self.audit, [])

    def test_malformed_password_inputs_fail_closed(self):
        for values in (
            (None, "NewSecurePass456", "NewSecurePass456"),
            ("CurrentPass123", None, "NewSecurePass456"),
            ("CurrentPass123", "NewSecurePass456", None),
            ("x" * 1025, "NewSecurePass456", "NewSecurePass456"),
        ):
            with self.subTest(values=tuple(type(v).__name__ for v in values)):
                changed, _ = self.function(*values)
                self.assertFalse(changed)
        self.assertTrue(self.stored_password_verifies("CurrentPass123"))


if __name__ == "__main__":
    unittest.main()
