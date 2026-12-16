import unittest

from modules.account_adapter import (
    AccountContextError,
    from_legacy_session_user,
)


class LegacyAccountAdapterTests(unittest.TestCase):
    def setUp(self):
        self.user = {
            "id": "a1b2c3legacy",
            "username": "ayna_user",
            "email": "ayna@example.test",
            "display_name": "Ayna",
            "role": "user",
        }

    def test_rejects_oversized_legacy_id(self):
        user = {
            "id": "x" * 129,
            "username": "member",
            "email": "member@example.test",
            "display_name": "Member",
            "role": "user",
        }
        with self.assertRaises(AccountContextError):
            from_legacy_session_user(user)

    def test_preserves_legacy_id_without_integer_coercion(self):
        context = from_legacy_session_user(self.user)
        self.assertEqual(context["legacy_user_id"], "a1b2c3legacy")
        self.assertIsInstance(context["legacy_user_id"], str)
        self.assertEqual(context["identity_source"], "legacy_app")

    def test_accepts_the_existing_app_current_user_shape(self):
        # Mirrors app.py current_user(): id plus authenticated profile fields.
        legacy_session_user = {
            "id": "legacy-text-id-001",
            "username": "existing_member",
            "email": "member@example.test",
            "display_name": "Existing Member",
            "role": "user",
        }
        context = from_legacy_session_user(legacy_session_user)
        self.assertEqual(context["legacy_user_id"], "legacy-text-id-001")
        self.assertEqual(context["display_name"], "Existing Member")

    def test_returns_only_minimal_account_context(self):
        context = from_legacy_session_user(self.user)
        self.assertEqual(
            set(context),
            {
                "legacy_user_id",
                "username",
                "email",
                "display_name",
                "role",
                "identity_source",
            },
        )

    def test_rejects_custom_user_dict_subclass_before_field_access(self):
        class HostileUserDict(dict):
            def get(self, key, default=None):
                raise RuntimeError("custom mapping behavior")

        with self.assertRaises(AccountContextError):
            from_legacy_session_user(HostileUserDict(self.user))

    def test_rejects_string_subclasses_in_identity_fields(self):
        class HostileString(str):
            def strip(self, *args, **kwargs):
                raise RuntimeError("hostile string behavior")

        for field in ("id", "username", "email", "display_name", "role"):
            with self.subTest(field=field):
                user = dict(self.user)
                user[field] = HostileString(user[field])
                with self.assertRaises(AccountContextError):
                    from_legacy_session_user(user)

    def test_rejects_missing_user(self):
        with self.assertRaises(AccountContextError):
            from_legacy_session_user(None)

    def test_rejects_missing_legacy_id(self):
        user = dict(self.user)
        user.pop("id")
        with self.assertRaises(AccountContextError):
            from_legacy_session_user(user)

    def test_rejects_missing_required_profile_field(self):
        user = dict(self.user)
        user["role"] = ""
        with self.assertRaises(AccountContextError):
            from_legacy_session_user(user)

    def test_rejects_whitespace_padded_legacy_id(self):
        for legacy_id in (" legacy-id", "legacy-id ", " legacy-id "):
            with self.subTest(legacy_id=legacy_id):
                user = dict(self.user)
                user["id"] = legacy_id
                with self.assertRaises(AccountContextError):
                    from_legacy_session_user(user)

    def test_rejects_whitespace_only_legacy_id(self):
        user = dict(self.user)
        user["id"] = "   "
        with self.assertRaises(AccountContextError):
            from_legacy_session_user(user)

    def test_rejects_non_string_profile_values(self):
        user = dict(self.user)
        user["email"] = 123
        with self.assertRaises(AccountContextError):
            from_legacy_session_user(user)

    def test_trims_profile_fields_and_rejects_padded_legacy_id(self):
        user = dict(self.user)
        user["username"] = "  ayna_user  "
        context = from_legacy_session_user(user)
        self.assertEqual(context["legacy_user_id"], "a1b2c3legacy")
        self.assertEqual(context["username"], "ayna_user")

        for legacy_id in (" legacy-id", "legacy-id ", " legacy-id "):
            with self.subTest(legacy_id=legacy_id):
                malformed = dict(self.user)
                malformed["id"] = legacy_id
                with self.assertRaises(AccountContextError):
                    from_legacy_session_user(malformed)

    def test_matches_authenticated_profile_with_session_generation_without_exporting_it(self):
        # authenticate_user() also supplies a server-side session generation.
        # The identity adapter must not turn that into a downstream profile field.
        user = dict(self.user)
        user.update({
            "session_generation": 12,
            "password_hash": "stored-hash",
            "password_salt": "stored-salt",
        })

        context = from_legacy_session_user(user)

        self.assertEqual(context["legacy_user_id"], "a1b2c3legacy")
        self.assertEqual(context["identity_source"], "legacy_app")
        self.assertNotIn("session_generation", context)
        self.assertNotIn("password_hash", context)
        self.assertNotIn("password_salt", context)
        self.assertEqual(user["session_generation"], 12)

    def test_does_not_return_password_or_secret_fields(self):
        user = dict(self.user)
        user.update({
            "password": "never-return-this",
            "password_hash": "hash",
            "password_salt": "salt",
            "access_token": "token",
        })
        context = from_legacy_session_user(user)
        self.assertNotIn("password", context)
        self.assertNotIn("password_hash", context)
        self.assertNotIn("password_salt", context)
        self.assertNotIn("access_token", context)


if __name__ == "__main__":
    unittest.main()
