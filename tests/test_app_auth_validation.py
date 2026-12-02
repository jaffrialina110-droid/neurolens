import ast
import hashlib
import hmac
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SOURCE = (ROOT / "app.py").read_text(encoding="utf-8")
TREE = ast.parse(SOURCE)


def extract_function(name, namespace):
    node = next(
        item for item in TREE.body
        if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef))
        and item.name == name
    )
    exec(compile(ast.Module(body=[node], type_ignores=[]), "app.py", "exec"), namespace)
    return namespace[name]


def make_hash(value, salt):
    digest = hashlib.pbkdf2_hmac("sha256", value.encode("utf-8"), salt, 310000)
    return salt.hex(), digest.hex()


class AppAuthenticationValidationTests(unittest.TestCase):
    def setUp(self):
        self.verify = extract_function(
            "verify_secret",
            {"hash_secret": make_hash, "hmac": hmac},
        )
        self.lookups = []
        self.user = {
            "id": "user-1",
            "username": "sample",
            "email": "sample@example.test",
            "display_name": "Sample",
            "role": "user",
            "active": True,
            "session_generation": 0,
            "password_salt": "",
            "password_hash": "",
        }
        self.user["password_salt"], self.user["password_hash"] = make_hash(
            "correct-password", b"s" * 32
        )
        self.lockout = {"failed_attempts": 0, "locked_until": None, "locked": False}
        self.recorded_failures = []
        self.cleared_identifiers = []
        self.authenticate = extract_function(
            "authenticate_user",
            {
                "db_fetch_one": lambda query, params: self.lookups.append(params) or self.user,
                "verify_secret": self.verify,
                "get_local_db": lambda: object(),
                "login_lockout_state": lambda factory, identifier, now: self.lockout,
                "record_login_failure": lambda factory, identifier, now: self.recorded_failures.append(identifier),
                "clear_login_failures": lambda factory, identifier: self.cleared_identifiers.append(identifier),
                "LoginRateLimitError": RuntimeError,
                "time": type("Clock", (), {"time": staticmethod(lambda: 100.0)})(),
            },
        )

    def test_valid_password_hash_verifies(self):
        self.assertTrue(self.verify(
            "correct-password",
            self.user["password_salt"],
            self.user["password_hash"],
        ))
        self.assertFalse(self.verify(
            "incorrect-password",
            self.user["password_salt"],
            self.user["password_hash"],
        ))

    def test_malformed_hashes_fail_before_password_derivation(self):
        for salt, digest in (
            ("", self.user["password_hash"]),
            ("a" * 62, self.user["password_hash"]),
            ("z" * 64, self.user["password_hash"]),
            (self.user["password_salt"], "z" * 64),
            (self.user["password_salt"], "00" * 31),
        ):
            with self.subTest(salt=salt, digest=digest):
                self.assertFalse(self.verify("correct-password", salt, digest))

    def test_non_string_and_oversized_passwords_fail_closed(self):
        class HostileString(str):
            def __len__(self):
                raise RuntimeError("hostile length")

        for value in (None, 123, "", "x" * 1025, HostileString("password")):
            with self.subTest(value=type(value).__name__):
                self.assertFalse(self.verify(
                    value, self.user["password_salt"], self.user["password_hash"]
                ))

    def test_invalid_login_inputs_do_not_query_database(self):
        for identifier, password in (
            (None, "correct-password"),
            (123, "correct-password"),
            ("", "correct-password"),
            ("x" * 255, "correct-password"),
            ("sample", None),
            ("sample", 123),
            ("sample", ""),
            ("sample", "x" * 1025),
        ):
            with self.subTest(identifier=type(identifier).__name__, password=type(password).__name__):
                self.assertIsNone(self.authenticate(identifier, password))
        self.assertEqual(self.lookups, [])

    def test_valid_login_normalizes_identifier_and_returns_minimal_user(self):
        result = self.authenticate(" SAMPLE ", "correct-password")
        self.assertEqual(self.lookups, [("sample", "sample")])
        self.assertEqual(result["id"], "user-1")
        self.assertEqual(set(result), {
            "id", "username", "email", "display_name", "role", "session_generation"
        })
        self.assertEqual(self.cleared_identifiers, ["sample"])

    def test_wrong_password_records_failure(self):
        self.assertIsNone(self.authenticate("sample", "wrong-password"))
        self.assertEqual(self.recorded_failures, ["sample"])
        self.assertEqual(self.cleared_identifiers, [])

    def test_active_lockout_blocks_before_account_lookup(self):
        self.lockout["locked"] = True
        self.assertIsNone(self.authenticate("sample", "correct-password"))
        self.assertEqual(self.lookups, [])
        self.assertEqual(self.recorded_failures, [])

    def test_unavailable_lockout_state_fails_closed(self):
        def unavailable(*args):
            raise RuntimeError("database unavailable")
        self.authenticate = extract_function(
            "authenticate_user",
            {
                "get_local_db": lambda: object(),
                "login_lockout_state": unavailable,
                "LoginRateLimitError": RuntimeError,
                "time": type("Clock", (), {"time": staticmethod(lambda: 100.0)})(),
            },
        )
        self.assertIsNone(self.authenticate("sample", "correct-password"))

    def test_sqlite_integer_active_flag_allows_valid_account(self):
        self.user["active"] = 1
        self.assertIsNotNone(self.authenticate("sample", "correct-password"))

    def test_inactive_or_unverifiable_accounts_fail_closed(self):
        for active in (False, 0, None, "1", 2):
            with self.subTest(active=active):
                self.user["active"] = active
                self.assertIsNone(self.authenticate("sample", "correct-password"))
        self.assertEqual(self.recorded_failures, ["sample"] * 5)


if __name__ == "__main__":
    unittest.main()
