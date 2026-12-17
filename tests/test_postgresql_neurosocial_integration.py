"""Disposable PostgreSQL integration tests for the NeuroSocial repositories.

Only runs when NEUROLENS_TEST_POSTGRES_DSN is explicitly supplied. Each test
creates a random schema, uses synthetic accounts, and drops that schema.
"""

import os
from pathlib import Path
import unittest
import uuid

try:
    import psycopg
    from psycopg import sql
except ImportError:  # pragma: no cover - exercised only in configured CI
    psycopg = None
    sql = None

from modules.authenticated_context import from_server_current_user
from modules.postgres_friend_repository import PostgresFriendRepository
from modules.postgres_friend_game_repository import PostgresFriendGameRepository
from modules.postgres_neurosocial_identity import resolve_neurosocial_account_id, resolve_neurosocial_context
from modules.postgres_neurosocial_services import PostgresNeuroSocialServices
from modules.postgres_neurosocial_identity_admin import (
    provision_neurosocial_identity_link,
    revoke_neurosocial_identity_link,
)
from modules.postgres_neurosocial_report_moderation import (
    list_pending_reports,
    review_report,
)


ROOT = Path(__file__).resolve().parents[1]
MIGRATIONS = (
    ROOT / "migrations/postgresql/001_neurosocial_friend_graph.sql",
    ROOT / "migrations/postgresql/002_neurosocial_friend_games.sql",
    ROOT / "migrations/postgresql/003_neurosocial_blocked_game_cancellation.sql",
    ROOT / "migrations/postgresql/004_neurosocial_identity_links.sql",
    ROOT / "migrations/postgresql/005_neurosocial_identity_link_admin.sql",
    ROOT / "migrations/postgresql/006_neurosocial_friend_mutes.sql",
    ROOT / "migrations/postgresql/007_neurosocial_friend_game_integrity.sql",
    ROOT / "migrations/postgresql/008_neurosocial_report_moderation.sql",
    ROOT / "migrations/postgresql/009_neurosocial_report_moderation_functions.sql",
)


@unittest.skipUnless(
    os.environ.get("NEUROLENS_TEST_POSTGRES_DSN") and psycopg,
    "Set NEUROLENS_TEST_POSTGRES_DSN and install psycopg to run disposable PostgreSQL integration tests.",
)
class PostgreSQLNeuroSocialIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.admin = psycopg.connect(os.environ["NEUROLENS_TEST_POSTGRES_DSN"], autocommit=True)
        self.schema = "nl_test_" + uuid.uuid4().hex
        self.migration_owner = "nl_migrator_" + uuid.uuid4().hex[:20]
        self.admin.execute(
            sql.SQL(
                "CREATE ROLE {} NOLOGIN NOINHERIT NOSUPERUSER NOCREATEDB "
                "NOCREATEROLE NOREPLICATION NOBYPASSRLS"
            ).format(sql.Identifier(self.migration_owner))
        )
        self.admin.execute(
            sql.SQL("CREATE SCHEMA {} AUTHORIZATION {}").format(
                sql.Identifier(self.schema), sql.Identifier(self.migration_owner)
            )
        )
        self.connection = psycopg.connect(os.environ["NEUROLENS_TEST_POSTGRES_DSN"])
        self.connection.execute(
            sql.SQL("SET search_path TO {}").format(sql.Identifier(self.schema))
        )
        self.connection.execute(
            sql.SQL("SET ROLE {}").format(sql.Identifier(self.migration_owner))
        )
        self.connection.execute(
            """
            CREATE TABLE users (
                id TEXT PRIMARY KEY,
                active BOOLEAN NOT NULL DEFAULT TRUE,
                username TEXT NOT NULL,
                display_name TEXT NOT NULL
            )
            """
        )
        self.connection.execute(
            """
            INSERT INTO users(id, username, display_name)
            VALUES ('account-a', 'alpha', 'Alpha'), ('account-b', 'bravo', 'Bravo'),
                   ('account-c', 'charlie', 'Charlie'), ('account-d', 'delta', 'Delta'), ('account-e', 'echo', 'Echo')
            """
        )
        for migration in MIGRATIONS:
            self.connection.execute(migration.read_text(encoding="utf-8"))
        self.connection.execute(
            """
            INSERT INTO neurosocial_identity_links
                (identity_provider, external_subject, user_id)
            VALUES
                ('legacy_app', 'account-a', 'account-a'),
                ('legacy_app', 'account-b', 'account-b'),
                ('legacy_app', 'account-c', 'account-c')
            """
        )
        self.connection.commit()
        self.connection.execute("RESET ROLE")
        self.connection.commit()

    def tearDown(self):
        if getattr(self, "connection", None):
            self.connection.rollback()
            self.connection.close()
        if getattr(self, "admin", None):
            self.admin.execute(
                sql.SQL("DROP SCHEMA IF EXISTS {} CASCADE").format(sql.Identifier(self.schema))
            )
            self.admin.execute(
                sql.SQL("DROP ROLE IF EXISTS {}").format(sql.Identifier(self.migration_owner))
            )
            self.admin.close()

    @staticmethod
    def legacy_context(account_id):
        return from_server_current_user(lambda: {
            "id": account_id,
            "username": account_id,
            "email": account_id + "@example.test",
            "display_name": account_id,
            "role": "user",
        })

    def context(self, account_id):
        """Resolve a pre-provisioned synthetic link on an isolated connection."""
        legacy = self.legacy_context(account_id)
        connection = psycopg.connect(os.environ["NEUROLENS_TEST_POSTGRES_DSN"])
        try:
            connection.execute(
                sql.SQL("SET search_path TO {}").format(sql.Identifier(self.schema))
            )
            return resolve_neurosocial_context(connection, legacy)
        finally:
            connection.close()

    def test_report_moderation_requires_allowlist_and_records_append_only_audit(self):
        actor = self.connection.execute("SELECT session_user").fetchone()[0]
        self.connection.execute(
            """
            INSERT INTO friend_reports(id, reporter_id, reported_id, category, details)
            VALUES ('report-moderation-1', 'account-a', 'account-b', 'harassment', 'synthetic report')
            """
        )
        self.connection.commit()

        with self.assertRaises(PermissionError):
            list_pending_reports(self.connection)
        self.connection.rollback()

        self.connection.execute(
            "INSERT INTO neurosocial_report_moderators (db_role) VALUES (%s)",
            (actor,),
        )
        self.connection.commit()

        queue = list_pending_reports(self.connection)
        self.assertEqual([item["id"] for item in queue], ["report-moderation-1"])
        result = review_report(
            self.connection, "report-moderation-1", "actioned", "Synthetic policy review."
        )
        self.assertEqual(result["status"], "actioned")
        self.connection.commit()

        audit = self.connection.execute(
            """
            SELECT report_id, reporter_id, reported_id, previous_status,
                   new_status, moderator_db_role, rationale
            FROM neurosocial_report_moderation_audit
            WHERE report_id = %s
            """,
            ("report-moderation-1",),
        ).fetchone()
        self.assertEqual(
            audit,
            (
                "report-moderation-1", "account-a", "account-b", "pending",
                "actioned", actor, "Synthetic policy review.",
            ),
        )
        with self.assertRaises(psycopg.errors.RaiseException):
            self.connection.execute(
                "UPDATE neurosocial_report_moderation_audit SET rationale = 'tampered' WHERE report_id = %s",
                ("report-moderation-1",),
            )
        self.connection.rollback()

    def test_report_moderation_rolls_back_status_when_audit_insert_fails(self):
        actor = self.connection.execute("SELECT session_user").fetchone()[0]
        self.connection.execute(
            "INSERT INTO neurosocial_report_moderators (db_role) VALUES (%s)",
            (actor,),
        )
        self.connection.execute(
            """
            INSERT INTO friend_reports(id, reporter_id, reported_id, category, details)
            VALUES ('report-moderation-rollback', 'account-a', 'account-b', 'spam', '')
            """
        )
        self.connection.execute(
            """
            CREATE FUNCTION reject_report_moderation_audit()
            RETURNS trigger LANGUAGE plpgsql AS $function$
            BEGIN
                RAISE EXCEPTION 'simulated moderation audit failure';
            END;
            $function$
            """
        )
        self.connection.execute(
            """
            CREATE TRIGGER reject_report_moderation_audit
            BEFORE INSERT ON neurosocial_report_moderation_audit
            FOR EACH ROW EXECUTE FUNCTION reject_report_moderation_audit()
            """
        )
        self.connection.commit()

        with self.assertRaises(psycopg.errors.RaiseException):
            review_report(
                self.connection, "report-moderation-rollback", "dismissed", "Synthetic test."
            )
        self.connection.rollback()
        status = self.connection.execute(
            "SELECT status FROM friend_reports WHERE id = %s",
            ("report-moderation-rollback",),
        ).fetchone()[0]
        self.assertEqual(status, "pending")
        self.connection.commit()

    def test_identity_links_require_explicit_provisioning_and_can_be_revoked(self):
        # No account mapping is inferred from equal IDs or created at login.
        self.assertIsNone(
            self.connection.execute(
                """
                SELECT user_id FROM neurosocial_identity_links
                WHERE identity_provider = 'legacy_app'
                  AND external_subject = 'legacy-user-42'
                  AND status = 'active'
                """
            ).fetchone()
        )
        self.connection.execute(
            """
            INSERT INTO neurosocial_identity_links
                (identity_provider, external_subject, user_id)
            VALUES ('legacy_app', 'legacy-user-42', 'account-d')
            """
        )
        self.connection.commit()
        linked = self.connection.execute(
            """
            SELECT user_id FROM neurosocial_identity_links
            WHERE identity_provider = 'legacy_app'
              AND external_subject = 'legacy-user-42'
              AND status = 'active'
            """
        ).fetchone()
        self.assertEqual(linked[0], "account-d")

        with self.assertRaises(psycopg.errors.UniqueViolation):
            self.connection.execute(
                """
                INSERT INTO neurosocial_identity_links
                    (identity_provider, external_subject, user_id)
                VALUES ('legacy_app', 'legacy-user-42', 'account-e')
                """
            )
        self.connection.rollback()

        self.connection.execute(
            """
            UPDATE neurosocial_identity_links
            SET status = 'revoked', revoked_at = CURRENT_TIMESTAMP
            WHERE identity_provider = 'legacy_app'
              AND external_subject = 'legacy-user-42'
            """
        )
        self.connection.commit()
        revoked = self.connection.execute(
            """
            SELECT status, revoked_at IS NOT NULL
            FROM neurosocial_identity_links
            WHERE identity_provider = 'legacy_app'
              AND external_subject = 'legacy-user-42'
            """
        ).fetchone()
        self.assertEqual(revoked, ("revoked", True))

    def test_account_labels_respect_pending_requests_and_blocks(self):
        services = PostgresNeuroSocialServices(self.connection)
        legacy_actor = self.legacy_context("account-a")
        self.assertEqual(
            services.account_label(legacy_actor, "account-b"),
            "Unavailable account",
        )

        friends = PostgresFriendRepository(self.connection)
        friends.send_friend_request(self.context("account-a"), "account-b")
        self.connection.commit()
        self.assertEqual(
            services.account_label(legacy_actor, "account-b"),
            "Bravo",
        )

        friends.block_user(self.context("account-a"), "account-b")
        self.connection.commit()
        self.assertEqual(
            services.account_label(legacy_actor, "account-b"),
            "Unavailable account",
        )

    def test_admin_identity_link_provisioning_and_revocation_are_audited(self):
        actor = self.connection.execute("SELECT session_user").fetchone()[0]
        self.connection.execute(
            "INSERT INTO neurosocial_identity_link_admins (db_role) VALUES (%s)",
            (actor,),
        )
        self.connection.commit()

        linked = provision_neurosocial_identity_link(
            self.connection,
            "legacy-admin-test",
            "account-e",
            "TEST-APPROVAL-001",
            "verified-account-ownership-and-consent",
        )
        self.assertEqual(linked["status"], "linked")
        self.connection.commit()

        revoked = revoke_neurosocial_identity_link(
            self.connection,
            "legacy-admin-test",
            "TEST-APPROVAL-002",
            "verified-revocation-request",
        )
        self.assertEqual(revoked["status"], "revoked")
        self.connection.commit()

        audit = self.connection.execute(
            """
            SELECT event_type, actor_db_role, approval_reference
            FROM neurosocial_identity_link_audit
            WHERE external_subject = %s
            ORDER BY audit_id
            """,
            ("legacy-admin-test",),
        ).fetchall()
        self.assertEqual(
            audit,
            [
                ("linked", actor, "TEST-APPROVAL-001"),
                ("revoked", actor, "TEST-APPROVAL-002"),
            ],
        )

    def test_admin_link_and_revocation_roll_back_when_audit_insert_fails(self):
        actor = self.connection.execute("SELECT session_user").fetchone()[0]
        self.connection.execute(
            "INSERT INTO neurosocial_identity_link_admins (db_role) VALUES (%s)",
            (actor,),
        )
        self.connection.commit()

        self.connection.execute(
            """
            CREATE FUNCTION reject_identity_audit_insert()
            RETURNS trigger LANGUAGE plpgsql AS $$
            BEGIN
                RAISE EXCEPTION 'simulated identity audit insert failure';
            END;
            $$
            """
        )
        self.connection.execute(
            """
            CREATE TRIGGER reject_identity_audit_insert
            BEFORE INSERT ON neurosocial_identity_link_audit
            FOR EACH ROW EXECUTE FUNCTION reject_identity_audit_insert()
            """
        )
        self.connection.commit()

        with self.assertRaises(psycopg.errors.RaiseException):
            provision_neurosocial_identity_link(
                self.connection,
                "legacy-audit-failure-provision",
                "account-e",
                "TEST-APPROVAL-AUDIT-FAIL-PROVISION",
                "verified-account-ownership-and-consent",
            )
        self.connection.rollback()

        missing_link = self.connection.execute(
            """
            SELECT 1 FROM neurosocial_identity_links
            WHERE identity_provider = 'legacy_app'
              AND external_subject = %s
            """,
            ("legacy-audit-failure-provision",),
        ).fetchone()
        self.assertIsNone(missing_link)
        self.connection.commit()

        self.connection.execute("DROP TRIGGER reject_identity_audit_insert ON neurosocial_identity_link_audit")
        self.connection.execute("DROP FUNCTION reject_identity_audit_insert()")
        self.connection.commit()

        provision_neurosocial_identity_link(
            self.connection,
            "legacy-audit-failure-revoke",
            "account-e",
            "TEST-APPROVAL-AUDIT-FAIL-SETUP",
            "verified-account-ownership-and-consent",
        )
        self.connection.commit()

        self.connection.execute(
            """
            CREATE FUNCTION reject_identity_audit_insert()
            RETURNS trigger LANGUAGE plpgsql AS $$
            BEGIN
                RAISE EXCEPTION 'simulated identity audit insert failure';
            END;
            $$
            """
        )
        self.connection.execute(
            """
            CREATE TRIGGER reject_identity_audit_insert
            BEFORE INSERT ON neurosocial_identity_link_audit
            FOR EACH ROW EXECUTE FUNCTION reject_identity_audit_insert()
            """
        )
        self.connection.commit()

        with self.assertRaises(psycopg.errors.RaiseException):
            revoke_neurosocial_identity_link(
                self.connection,
                "legacy-audit-failure-revoke",
                "TEST-APPROVAL-AUDIT-FAIL-REVOKE",
                "verified-revocation-request",
            )
        self.connection.rollback()

        row = self.connection.execute(
            """
            SELECT status, revoked_at
            FROM neurosocial_identity_links
            WHERE identity_provider = 'legacy_app'
              AND external_subject = %s
            """,
            ("legacy-audit-failure-revoke",),
        ).fetchone()
        self.assertEqual(row, ("active", None))
        audit_count = self.connection.execute(
            """
            SELECT COUNT(*) FROM neurosocial_identity_link_audit
            WHERE external_subject = %s
            """,
            ("legacy-audit-failure-revoke",),
        ).fetchone()[0]
        self.assertEqual(audit_count, 1)

    def test_unallowlisted_and_inactive_admins_cannot_provision_identity_links(self):
        from modules.postgres_neurosocial_identity_admin import NeuroSocialIdentityAdministrationError

        actor = self.connection.execute("SELECT session_user").fetchone()[0]
        with self.assertRaises(NeuroSocialIdentityAdministrationError):
            provision_neurosocial_identity_link(
                self.connection,
                "legacy-unapproved-admin",
                "account-e",
                "TEST-APPROVAL-DENIED",
                "verified-account-ownership-and-consent",
            )
        self.connection.rollback()

        self.connection.execute(
            "INSERT INTO neurosocial_identity_link_admins (db_role, active) VALUES (%s, FALSE)",
            (actor,),
        )
        self.connection.commit()
        with self.assertRaises(NeuroSocialIdentityAdministrationError):
            provision_neurosocial_identity_link(
                self.connection,
                "legacy-inactive-admin",
                "account-e",
                "TEST-APPROVAL-INACTIVE",
                "verified-account-ownership-and-consent",
            )
        self.connection.rollback()

        rows = self.connection.execute(
            """
            SELECT external_subject FROM neurosocial_identity_links
            WHERE external_subject IN (%s, %s)
            """,
            ("legacy-unapproved-admin", "legacy-inactive-admin"),
        ).fetchall()
        self.assertEqual(rows, [])

    def test_concurrent_identity_provisioning_cannot_link_one_subject_twice(self):
        from concurrent.futures import ThreadPoolExecutor
        from threading import Barrier

        actor = self.connection.execute("SELECT session_user").fetchone()[0]
        self.connection.execute(
            "INSERT INTO neurosocial_identity_link_admins (db_role) VALUES (%s)",
            (actor,),
        )
        self.connection.commit()

        barrier = Barrier(2)
        dsn = os.environ["NEUROLENS_TEST_POSTGRES_DSN"]

        def attempt(target_id):
            connection = psycopg.connect(dsn)
            try:
                connection.execute(
                    sql.SQL("SET search_path TO {}").format(sql.Identifier(self.schema))
                )
                barrier.wait(timeout=10)
                try:
                    result = provision_neurosocial_identity_link(
                        connection,
                        "legacy-concurrent-single-subject",
                        target_id,
                        "TEST-APPROVAL-CONCURRENT-" + target_id,
                        "verified-account-ownership-and-consent",
                    )
                    connection.commit()
                    return ("linked", result["postgres_user_id"])
                except psycopg.errors.UniqueViolation:
                    connection.rollback()
                    return ("rejected", target_id)
            finally:
                connection.close()

        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(attempt, ("account-d", "account-e")))

        self.assertEqual(sorted(item[0] for item in results), ["linked", "rejected"])
        mapping = self.connection.execute(
            """
            SELECT user_id FROM neurosocial_identity_links
            WHERE identity_provider = 'legacy_app'
              AND external_subject = %s
              AND status = 'active'
            """,
            ("legacy-concurrent-single-subject",),
        ).fetchall()
        self.assertEqual(len(mapping), 1)
        audit = self.connection.execute(
            """
            SELECT COUNT(*) FROM neurosocial_identity_link_audit
            WHERE external_subject = %s AND event_type = 'linked'
            """,
            ("legacy-concurrent-single-subject",),
        ).fetchone()[0]
        self.assertEqual(audit, 1)

    def test_revoked_identity_subject_cannot_be_relinked_implicitly(self):
        actor = self.connection.execute("SELECT session_user").fetchone()[0]
        self.connection.execute(
            "INSERT INTO neurosocial_identity_link_admins (db_role) VALUES (%s)",
            (actor,),
        )
        self.connection.commit()

        provision_neurosocial_identity_link(
            self.connection,
            "legacy-terminal-revocation",
            "account-d",
            "TEST-APPROVAL-RELINK-SETUP",
            "verified-account-ownership-and-consent",
        )
        self.connection.commit()
        revoke_neurosocial_identity_link(
            self.connection,
            "legacy-terminal-revocation",
            "TEST-APPROVAL-RELINK-REVOKE",
            "verified-revocation-request",
        )
        self.connection.commit()

        with self.assertRaises(psycopg.errors.UniqueViolation):
            provision_neurosocial_identity_link(
                self.connection,
                "legacy-terminal-revocation",
                "account-e",
                "TEST-APPROVAL-RELINK-NEW",
                "verified-account-ownership-and-consent",
            )
        self.connection.rollback()

        row = self.connection.execute(
            """
            SELECT user_id, status, revoked_at IS NOT NULL
            FROM neurosocial_identity_links
            WHERE identity_provider = 'legacy_app'
              AND external_subject = %s
            """,
            ("legacy-terminal-revocation",),
        ).fetchone()
        self.assertEqual(row, ("account-d", "revoked", True))
        events = self.connection.execute(
            """
            SELECT event_type FROM neurosocial_identity_link_audit
            WHERE external_subject = %s ORDER BY audit_id
            """,
            ("legacy-terminal-revocation",),
        ).fetchall()
        self.assertEqual(events, [("linked",), ("revoked",)])

    def test_account_deletion_cascades_identity_link_but_preserves_minimal_audit(self):
        actor = self.connection.execute("SELECT session_user").fetchone()[0]
        self.connection.execute(
            "INSERT INTO neurosocial_identity_link_admins (db_role) VALUES (%s)",
            (actor,),
        )
        self.connection.commit()

        provision_neurosocial_identity_link(
            self.connection,
            "legacy-account-deletion-case",
            "account-e",
            "TEST-APPROVAL-DELETE-SETUP",
            "verified-account-ownership-and-consent",
        )
        self.connection.commit()

        self.connection.execute("DELETE FROM users WHERE id = %s", ("account-e",))
        self.connection.commit()

        link = self.connection.execute(
            """
            SELECT 1 FROM neurosocial_identity_links
            WHERE identity_provider = 'legacy_app'
              AND external_subject = %s
            """,
            ("legacy-account-deletion-case",),
        ).fetchone()
        self.assertIsNone(link)

        audit = self.connection.execute(
            """
            SELECT event_type, external_subject, user_id, approval_reference
            FROM neurosocial_identity_link_audit
            WHERE external_subject = %s
            """,
            ("legacy-account-deletion-case",),
        ).fetchall()
        self.assertEqual(
            audit,
            [("linked", "legacy-account-deletion-case", "account-e", "TEST-APPROVAL-DELETE-SETUP")],
        )

    def test_account_deletion_cascades_social_graph_and_game_records(self):
        self.connection.execute(
            "INSERT INTO friend_request_preferences (user_id) VALUES ('account-b')"
        )
        self.connection.execute(
            """
            INSERT INTO friend_requests (id, requester_id, recipient_id, status)
            VALUES ('delete-request', 'account-a', 'account-b', 'pending')
            """
        )
        self.connection.execute(
            """
            INSERT INTO friend_request_events (id, requester_id, recipient_id)
            VALUES ('delete-event', 'account-a', 'account-b')
            """
        )
        self.connection.execute(
            """
            INSERT INTO friend_reports (id, reporter_id, reported_id, category)
            VALUES ('delete-report', 'account-a', 'account-b', 'other')
            """
        )
        self.connection.execute(
            """
            INSERT INTO friendships (user_low_id, user_high_id)
            VALUES ('account-a', 'account-b')
            """
        )
        self.connection.execute(
            """
            INSERT INTO friend_blocks (blocker_id, blocked_id)
            VALUES ('account-a', 'account-b')
            """
        )
        self.connection.execute(
            """
            INSERT INTO friend_game_sessions
                (id, challenger_id, opponent_id, game_type, challenge_data, opponent_challenge_data)
            VALUES (
                'delete-game', 'account-a', 'account-b', 'memory_sequence',
                '{"sequence": [2, 4, 8]}', '{"sequence": [3, 6, 9]}'
            )
            """
        )
        self.connection.commit()

        self.connection.execute("DELETE FROM users WHERE id = %s", ("account-b",))
        self.connection.commit()

        checks = {
            "friend_request_preferences": ("user_id",),
            "friend_requests": ("requester_id", "recipient_id"),
            "friend_request_events": ("requester_id", "recipient_id"),
            "friend_reports": ("reporter_id", "reported_id"),
            "friendships": ("user_low_id", "user_high_id"),
            "friend_blocks": ("blocker_id", "blocked_id"),
            "friend_game_sessions": ("challenger_id", "opponent_id"),
        }
        for table, columns in checks.items():
            predicate = " OR ".join(f"{column} = %s" for column in columns)
            row = self.connection.execute(
                f"SELECT COUNT(*) FROM {table} WHERE {predicate}",
                tuple("account-b" for _ in columns),
            ).fetchone()
            self.assertEqual(row[0], 0, f"{table} retained rows for deleted account")

    def test_unallowlisted_admin_cannot_revoke_existing_identity_link(self):
        from modules.postgres_neurosocial_identity_admin import NeuroSocialIdentityAdministrationError

        with self.assertRaises(NeuroSocialIdentityAdministrationError):
            revoke_neurosocial_identity_link(
                self.connection,
                "account-a",
                "TEST-APPROVAL-UNAUTHORIZED-REVOKE",
                "verified-revocation-request",
            )
        self.connection.rollback()

        row = self.connection.execute(
            """
            SELECT status, revoked_at
            FROM neurosocial_identity_links
            WHERE identity_provider = 'legacy_app'
              AND external_subject = 'account-a'
            """
        ).fetchone()
        self.assertEqual(row, ("active", None))

    def test_identity_audit_rejects_update_and_delete(self):
        actor = self.connection.execute("SELECT session_user").fetchone()[0]
        self.connection.execute(
            "INSERT INTO neurosocial_identity_link_admins (db_role) VALUES (%s)",
            (actor,),
        )
        self.connection.commit()
        provision_neurosocial_identity_link(
            self.connection,
            "legacy-audit-immutable",
            "account-e",
            "TEST-APPROVAL-AUDIT",
            "verified-account-ownership-and-consent",
        )
        self.connection.commit()

        with self.assertRaises(psycopg.errors.RaiseException):
            self.connection.execute(
                "UPDATE neurosocial_identity_link_audit SET approval_reference = %s WHERE external_subject = %s",
                ("TAMPERED", "legacy-audit-immutable"),
            )
        self.connection.rollback()

        with self.assertRaises(psycopg.errors.RaiseException):
            self.connection.execute(
                "DELETE FROM neurosocial_identity_link_audit WHERE external_subject = %s",
                ("legacy-audit-immutable",),
            )
        self.connection.rollback()

        audit = self.connection.execute(
            "SELECT approval_reference FROM neurosocial_identity_link_audit WHERE external_subject = %s",
            ("legacy-audit-immutable",),
        ).fetchone()
        self.assertEqual(audit[0], "TEST-APPROVAL-AUDIT")

    def test_failed_audit_insert_rolls_back_identity_link_provisioning(self):
        actor = self.connection.execute("SELECT session_user").fetchone()[0]
        self.connection.execute(
            "INSERT INTO neurosocial_identity_link_admins (db_role) VALUES (%s)",
            (actor,),
        )
        self.connection.execute(
            """
            CREATE FUNCTION reject_neurosocial_test_audit_insert()
            RETURNS TRIGGER LANGUAGE plpgsql AS $trigger$
            BEGIN
                RAISE EXCEPTION 'simulated audit storage failure';
            END;
            $trigger$
            """
        )
        self.connection.execute(
            """
            CREATE TRIGGER trg_test_reject_neurosocial_audit
            BEFORE INSERT ON neurosocial_identity_link_audit
            FOR EACH ROW EXECUTE FUNCTION reject_neurosocial_test_audit_insert()
            """
        )
        self.connection.commit()

        with self.assertRaises(psycopg.errors.RaiseException):
            provision_neurosocial_identity_link(
                self.connection,
                "legacy-audit-failure",
                "account-e",
                "TEST-APPROVAL-FAIL",
                "verified-account-ownership-and-consent",
            )
        self.connection.rollback()

        link = self.connection.execute(
            "SELECT 1 FROM neurosocial_identity_links WHERE external_subject = %s",
            ("legacy-audit-failure",),
        ).fetchone()
        self.assertIsNone(link)

    def test_failed_revocation_audit_insert_keeps_identity_link_active(self):
        actor = self.connection.execute("SELECT session_user").fetchone()[0]
        self.connection.execute(
            "INSERT INTO neurosocial_identity_link_admins (db_role) VALUES (%s)",
            (actor,),
        )
        self.connection.commit()
        provision_neurosocial_identity_link(
            self.connection,
            "legacy-revoke-audit-failure",
            "account-e",
            "TEST-APPROVAL-REVOKE-SETUP",
            "verified-account-ownership-and-consent",
        )
        self.connection.commit()

        self.connection.execute(
            """
            CREATE FUNCTION reject_neurosocial_revoke_audit_insert()
            RETURNS TRIGGER LANGUAGE plpgsql AS $trigger$
            BEGIN
                RAISE EXCEPTION 'simulated revocation audit failure';
            END;
            $trigger$
            """
        )
        self.connection.execute(
            """
            CREATE TRIGGER trg_test_reject_neurosocial_revoke_audit
            BEFORE INSERT ON neurosocial_identity_link_audit
            FOR EACH ROW EXECUTE FUNCTION reject_neurosocial_revoke_audit_insert()
            """
        )
        self.connection.commit()

        with self.assertRaises(psycopg.errors.RaiseException):
            revoke_neurosocial_identity_link(
                self.connection,
                "legacy-revoke-audit-failure",
                "TEST-APPROVAL-REVOKE-FAIL",
                "verified-revocation-request",
            )
        self.connection.rollback()

        status = self.connection.execute(
            "SELECT status FROM neurosocial_identity_links WHERE external_subject = %s",
            ("legacy-revoke-audit-failure",),
        ).fetchone()[0]
        self.assertEqual(status, "active")

    def test_verified_legacy_identity_resolves_only_through_active_link(self):
        context = self.legacy_context("legacy-user-43")
        with self.assertRaises(ValueError):
            resolve_neurosocial_account_id(self.connection, context)

        self.connection.execute(
            """
            INSERT INTO neurosocial_identity_links
                (identity_provider, external_subject, user_id)
            VALUES ('legacy_app', 'legacy-user-43', 'account-d')
            """
        )
        self.connection.commit()
        self.assertEqual(
            resolve_neurosocial_account_id(self.connection, context),
            "account-d",
        )

        self.connection.execute(
            """
            UPDATE neurosocial_identity_links
            SET status = 'revoked', revoked_at = CURRENT_TIMESTAMP
            WHERE identity_provider = 'legacy_app'
              AND external_subject = 'legacy-user-43'
            """
        )
        self.connection.commit()
        with self.assertRaises(ValueError):
            resolve_neurosocial_account_id(self.connection, context)

        self.connection.execute("UPDATE users SET active = FALSE WHERE id = 'account-d'")
        self.connection.commit()
        with self.assertRaises(ValueError):
            resolve_neurosocial_account_id(self.connection, context)

    def test_friend_request_acceptance_listing_and_block_revocation(self):
        repository = PostgresFriendRepository(self.connection)
        request_id = repository.send_friend_request(self.context("account-a"), "account-b")
        self.connection.commit()
        repository.accept_friend_request(self.context("account-b"), request_id)
        self.connection.commit()
        friends = repository.list_friends(self.context("account-a"))
        self.assertEqual([row[0] for row in friends], ["account-b"])
        repository.block_user(self.context("account-a"), "account-b")
        self.connection.commit()
        self.assertEqual(repository.list_friends(self.context("account-a")), [])
        self.assertTrue(repository.list_blocked_users(self.context("account-a")))

    def test_only_recipient_can_accept_pending_friend_request(self):
        repository = PostgresFriendRepository(self.connection)
        request_id = repository.send_friend_request(
            self.context("account-a"), "account-b"
        )
        self.connection.commit()

        with self.assertRaises(ValueError):
            repository.accept_friend_request(self.context("account-c"), request_id)
        self.connection.rollback()

        status = self.connection.execute(
            "SELECT status FROM friend_requests WHERE id = %s",
            (request_id,),
        ).fetchone()[0]
        self.assertEqual(status, "pending")
        self.assertEqual(repository.list_friends(self.context("account-a")), [])

        repository.accept_friend_request(self.context("account-b"), request_id)
        self.connection.commit()
        self.assertEqual(
            [row[0] for row in repository.list_friends(self.context("account-a"))],
            ["account-b"],
        )

    def test_unblocking_does_not_restore_cancelled_friend_request(self):
        repository = PostgresFriendRepository(self.connection)
        old_request_id = repository.send_friend_request(
            self.context("account-a"), "account-b"
        )
        self.connection.commit()

        repository.block_user(self.context("account-b"), "account-a")
        self.connection.commit()
        old_status = self.connection.execute(
            "SELECT status FROM friend_requests WHERE id = %s",
            (old_request_id,),
        ).fetchone()[0]
        self.assertEqual(old_status, "cancelled")

        self.assertTrue(repository.unblock_user(self.context("account-b"), "account-a"))
        self.connection.commit()
        self.assertEqual(
            repository.list_incoming_requests(self.context("account-b")), []
        )
        self.assertEqual(
            repository.list_outgoing_requests(self.context("account-a")), []
        )

        new_request_id = repository.send_friend_request(
            self.context("account-a"), "account-b"
        )
        self.connection.commit()
        self.assertNotEqual(new_request_id, old_request_id)
        self.assertEqual(
            [row[0] for row in repository.list_incoming_requests(self.context("account-b"))],
            [new_request_id],
        )

    def test_unblocking_does_not_restore_removed_friendship(self):
        repository = PostgresFriendRepository(self.connection)
        request_id = repository.send_friend_request(
            self.context("account-a"), "account-b"
        )
        self.connection.commit()
        repository.accept_friend_request(self.context("account-b"), request_id)
        self.connection.commit()

        repository.block_user(self.context("account-a"), "account-b")
        self.connection.commit()
        self.assertEqual(repository.list_friends(self.context("account-a")), [])

        self.assertTrue(repository.unblock_user(self.context("account-a"), "account-b"))
        self.connection.commit()
        self.assertEqual(repository.list_friends(self.context("account-a")), [])
        self.assertFalse(repository.unblock_user(self.context("account-a"), "account-b"))

        new_request_id = repository.send_friend_request(
            self.context("account-a"), "account-b"
        )
        self.connection.commit()
        self.assertNotEqual(new_request_id, request_id)
        self.assertEqual(repository.list_friends(self.context("account-a")), [])

    def test_game_challenge_is_private_until_accepted_and_scores_are_server_computed(self):
        friends = PostgresFriendRepository(self.connection)
        request_id = friends.send_friend_request(self.context("account-a"), "account-b")
        self.connection.commit()
        friends.accept_friend_request(self.context("account-b"), request_id)
        self.connection.commit()

        games = PostgresFriendGameRepository(self.connection)
        game_id = games.create_challenge(
            self.context("account-a"), "account-b", "memory_sequence"
        )
        self.connection.commit()
        pending_view = games.get_session(self.context("account-b"), game_id)
        self.assertIsNone(pending_view["challenge"])
        games.accept_challenge(self.context("account-b"), game_id)
        self.connection.commit()
        self.assertEqual(
            [item["id"] for item in games.list_sessions(self.context("account-a"), "active")],
            [game_id],
        )
        self.assertEqual(
            [item["id"] for item in games.list_sessions(self.context("account-a"))],
            [game_id],
        )

        challenge_a = games.get_session(self.context("account-a"), game_id)["challenge"]
        challenge_b = games.get_session(self.context("account-b"), game_id)["challenge"]
        self.assertNotEqual(challenge_a["sequence"], challenge_b["sequence"])
        score_a = games.submit_answer(
            self.context("account-a"), game_id, challenge_a["sequence"]
        )
        self.connection.commit()
        self.assertEqual(score_a, 6)
        self.assertEqual(
            games.get_session(self.context("account-a"), game_id)["status"],
            "active",
        )
        self.connection.commit()
        score_b = games.submit_answer(
            self.context("account-b"), game_id, challenge_b["sequence"]
        )
        self.connection.commit()
        self.assertEqual(score_b, 6)
        self.assertEqual(
            games.get_session(self.context("account-a"), game_id)["status"],
            "completed",
        )

    def test_game_integrity_constraints_reject_missing_or_non_object_opponent_payload(self):
        with self.assertRaises(psycopg.errors.NotNullViolation):
            self.connection.execute(
                """
                INSERT INTO friend_game_sessions
                    (id, challenger_id, opponent_id, game_type, status,
                     challenge_data, opponent_challenge_data)
                VALUES ('bad-null-payload', 'account-a', 'account-b',
                        'memory_sequence', 'pending', '{}'::jsonb, NULL)
                """
            )
        self.connection.rollback()

        with self.assertRaises(psycopg.errors.CheckViolation):
            self.connection.execute(
                """
                INSERT INTO friend_game_sessions
                    (id, challenger_id, opponent_id, game_type, status,
                     challenge_data, opponent_challenge_data)
                VALUES ('bad-array-payload', 'account-a', 'account-b',
                        'memory_sequence', 'pending', '{}'::jsonb, '[]'::jsonb)
                """
            )
        self.connection.rollback()

    def test_completed_game_requires_both_scores(self):
        with self.assertRaises(psycopg.errors.CheckViolation):
            self.connection.execute(
                """
                INSERT INTO friend_game_sessions
                    (id, challenger_id, opponent_id, game_type, status,
                     challenge_data, opponent_challenge_data,
                     challenger_score, opponent_score)
                VALUES ('bad-completed-score', 'account-a', 'account-b',
                        'memory_sequence', 'completed', '{}'::jsonb, '{}'::jsonb,
                        6, NULL)
                """
            )
        self.connection.rollback()

    def test_friend_search_treats_like_wildcards_as_literal_text(self):
        self.connection.execute(
            "UPDATE users SET username = %s WHERE id = %s",
            ("bravo%_!special", "account-b"),
        )
        self.connection.execute(
            """
            INSERT INTO friend_request_preferences(user_id, allow_requests, discoverable)
            VALUES (%s, TRUE, TRUE)
            """,
            ("account-b",),
        )
        self.connection.commit()

        repository = PostgresFriendRepository(self.connection)
        matches = repository.search_friend_candidates(self.context("account-a"), "%_!")
        self.assertEqual([row[0] for row in matches], ["account-b"])

    def test_concurrent_reciprocal_friend_requests_create_only_one_pending_request(self):
        from concurrent.futures import ThreadPoolExecutor
        from threading import Barrier

        barrier = Barrier(2)
        dsn = os.environ["NEUROLENS_TEST_POSTGRES_DSN"]

        contexts = {account_id: self.context(account_id) for account_id in ("account-a", "account-b")}

        def attempt(sender, recipient, actor_context):
            connection = psycopg.connect(dsn)
            try:
                connection.execute(
                    sql.SQL("SET search_path TO {}").format(sql.Identifier(self.schema))
                )
                barrier.wait(timeout=10)
                repository = PostgresFriendRepository(connection)
                try:
                    request_id = repository.send_friend_request(actor_context, recipient)
                    connection.commit()
                    return ("created", request_id)
                except ValueError as exc:
                    connection.rollback()
                    return ("rejected", str(exc))
            finally:
                connection.close()

        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(
                lambda pair: attempt(pair[0], pair[1], contexts[pair[0]]),
                (("account-a", "account-b"), ("account-b", "account-a")),
            ))

        self.assertEqual(
            sorted(result[0] for result in results),
            ["created", "rejected"],
        )
        pending_count = self.connection.execute(
            "SELECT COUNT(*) FROM friend_requests WHERE status = 'pending'"
        ).fetchone()[0]
        event_count = self.connection.execute(
            "SELECT COUNT(*) FROM friend_request_events"
        ).fetchone()[0]
        self.assertEqual(pending_count, 1)
        self.assertEqual(event_count, 1)

    def test_blocking_friend_cancels_pending_and_active_game_sessions(self):
        friends = PostgresFriendRepository(self.connection)
        request_id = friends.send_friend_request(
            self.context("account-a"), "account-b"
        )
        self.connection.commit()
        friends.accept_friend_request(self.context("account-b"), request_id)
        self.connection.commit()

        games = PostgresFriendGameRepository(self.connection)
        pending_id = games.create_challenge(
            self.context("account-a"), "account-b", "memory_sequence"
        )
        self.connection.commit()
        active_id = games.create_challenge(
            self.context("account-b"), "account-a", "attention_search"
        )
        self.connection.commit()
        games.accept_challenge(self.context("account-a"), active_id)
        self.connection.commit()

        friends.block_user(self.context("account-a"), "account-b")
        self.connection.commit()

        statuses = self.connection.execute(
            """
            SELECT id, status FROM friend_game_sessions
            WHERE id = ANY(%s)
            ORDER BY id
            """,
            ([pending_id, active_id],),
        ).fetchall()
        self.assertEqual(
            {game_id: status for game_id, status in statuses},
            {pending_id: "cancelled", active_id: "cancelled"},
        )

    def test_blocking_friend_revokes_existing_game_session_access(self):
        friends = PostgresFriendRepository(self.connection)
        request_id = friends.send_friend_request(self.context("account-a"), "account-b")
        self.connection.commit()
        friends.accept_friend_request(self.context("account-b"), request_id)
        self.connection.commit()

        games = PostgresFriendGameRepository(self.connection)
        game_id = games.create_challenge(
            self.context("account-a"), "account-b", "memory_sequence"
        )
        self.connection.commit()
        games.accept_challenge(self.context("account-b"), game_id)
        self.connection.commit()

        friends.block_user(self.context("account-a"), "account-b")
        self.connection.commit()

        with self.assertRaises(ValueError):
            games.get_session(self.context("account-a"), game_id)
        with self.assertRaises(ValueError):
            games.get_session(self.context("account-b"), game_id)
        self.assertEqual(games.list_sessions(self.context("account-a")), [])
        self.assertEqual(games.list_sessions(self.context("account-b")), [])

    def test_blocking_friend_prevents_answers_in_existing_game(self):
        friends = PostgresFriendRepository(self.connection)
        request_id = friends.send_friend_request(self.context("account-a"), "account-b")
        self.connection.commit()
        friends.accept_friend_request(self.context("account-b"), request_id)
        self.connection.commit()

        games = PostgresFriendGameRepository(self.connection)
        game_id = games.create_challenge(
            self.context("account-a"), "account-b", "memory_sequence"
        )
        self.connection.commit()
        games.accept_challenge(self.context("account-b"), game_id)
        self.connection.commit()

        answer_a = games.get_session(self.context("account-a"), game_id)["challenge"]["sequence"]
        answer_b = games.get_session(self.context("account-b"), game_id)["challenge"]["sequence"]
        friends.block_user(self.context("account-a"), "account-b")
        self.connection.commit()

        with self.assertRaises(ValueError):
            games.submit_answer(self.context("account-a"), game_id, answer_a)
        with self.assertRaises(ValueError):
            games.submit_answer(self.context("account-b"), game_id, answer_b)

    def test_friend_mute_hides_discovery_and_both_request_directions(self):
        friends = PostgresFriendRepository(self.connection)
        actor = self.context("account-a")
        other = self.context("account-b")
        friends.set_discovery_preference(other, True)
        self.connection.commit()

        self.assertEqual(
            [row[0] for row in friends.search_friend_candidates(actor, "bravo")],
            ["account-b"],
        )
        self.assertTrue(friends.mute_user(actor, "account-b"))
        self.connection.commit()

        self.assertEqual(friends.search_friend_candidates(actor, "bravo"), [])
        self.assertEqual(friends.list_muted_users(actor)[0][0], "account-b")
        with self.assertRaisesRegex(ValueError, "not available"):
            friends.send_friend_request(actor, "account-b")
        with self.assertRaisesRegex(ValueError, "not available"):
            friends.send_friend_request(other, "account-a")
        self.connection.rollback()

    def test_friend_mute_hides_pending_requests_but_preserves_existing_friendship(self):
        friends = PostgresFriendRepository(self.connection)
        actor = self.context("account-a")
        other = self.context("account-b")

        request_id = friends.send_friend_request(other, "account-a")
        self.connection.commit()
        self.assertEqual(len(friends.list_incoming_requests(actor)), 1)

        friends.mute_user(actor, "account-b")
        self.connection.commit()
        self.assertEqual(friends.list_incoming_requests(actor), [])
        self.assertEqual(friends.list_outgoing_requests(other), [])

        self.assertTrue(friends.unmute_user(actor, "account-b"))
        self.connection.commit()
        self.assertEqual(len(friends.list_incoming_requests(actor)), 1)
        friends.accept_friend_request(actor, request_id)
        self.connection.commit()
        self.assertEqual([row[0] for row in friends.list_friends(actor)], ["account-b"])

        friends.mute_user(actor, "account-b")
        self.connection.commit()
        self.assertEqual([row[0] for row in friends.list_friends(actor)], ["account-b"])
        self.assertTrue(friends.unmute_user(actor, "account-b"))
        self.connection.commit()
        self.assertEqual([row[0] for row in friends.list_friends(actor)], ["account-b"])

    def test_friend_discovery_respects_opt_out_and_block_preferences(self):
        repository = PostgresFriendRepository(self.connection)
        self.connection.execute(
            """
            INSERT INTO friend_request_preferences(user_id, allow_requests, discoverable)
            VALUES (%s, TRUE, TRUE)
            """,
            ("account-b",),
        )
        self.connection.commit()

        self.assertEqual(
            [row[0] for row in repository.search_friend_candidates(
                self.context("account-a"), "bravo"
            )],
            ["account-b"],
        )

        repository.set_discovery_preference(self.context("account-b"), False)
        self.connection.commit()
        self.assertEqual(
            repository.search_friend_candidates(self.context("account-a"), "bravo"),
            [],
        )

        repository.set_discovery_preference(self.context("account-b"), True)
        repository.set_request_preference(self.context("account-b"), False)
        self.connection.commit()
        self.assertEqual(
            repository.search_friend_candidates(self.context("account-a"), "bravo"),
            [],
        )

        repository.set_request_preference(self.context("account-b"), True)
        self.connection.commit()
        repository.block_user(self.context("account-b"), "account-a")
        self.connection.commit()
        self.assertEqual(
            repository.search_friend_candidates(self.context("account-a"), "bravo"),
            [],
        )

    def test_outgoing_friend_request_can_only_be_cancelled_by_requester(self):
        repository = PostgresFriendRepository(self.connection)
        request_id = repository.send_friend_request(self.context("account-a"), "account-b")
        self.connection.commit()

        with self.assertRaises(ValueError):
            repository.cancel_friend_request(self.context("account-b"), request_id)
        self.connection.rollback()

        self.assertEqual(
            [row[0] for row in repository.list_outgoing_requests(self.context("account-a"))],
            [request_id],
        )
        repository.cancel_friend_request(self.context("account-a"), request_id)
        self.connection.commit()
        self.assertEqual(repository.list_outgoing_requests(self.context("account-a")), [])
        status = self.connection.execute(
            "SELECT status FROM friend_requests WHERE id = %s", (request_id,)
        ).fetchone()[0]
        self.assertEqual(status, "cancelled")

    def test_user_reports_are_stored_with_validated_category_and_details(self):
        repository = PostgresFriendRepository(self.connection)
        report_id = repository.report_user(
            self.context("account-a"), "account-b", "harassment", "Repeated unwanted messages."
        )
        self.connection.commit()

        row = self.connection.execute(
            """
            SELECT reporter_id, reported_id, category, details, status
            FROM friend_reports WHERE id = %s
            """,
            (report_id,),
        ).fetchone()
        self.assertEqual(
            row,
            (
                "account-a", "account-b", "harassment",
                "Repeated unwanted messages.", "pending",
            ),
        )

        with self.assertRaises(ValueError):
            repository.report_user(
                self.context("account-a"), "account-b", "unknown_category"
            )
        self.connection.rollback()

    def test_deactivated_accounts_cannot_send_or_accept_friend_requests(self):
        repository = PostgresFriendRepository(self.connection)
        request_id = repository.send_friend_request(self.context("account-a"), "account-b")
        self.connection.commit()

        self.connection.execute(
            "UPDATE users SET active = FALSE WHERE id = %s", ("account-a",)
        )
        self.connection.commit()

        with self.assertRaises(ValueError):
            repository.accept_friend_request(self.context("account-b"), request_id)
        self.connection.rollback()

        with self.assertRaises(ValueError):
            repository.send_friend_request(self.context("account-b"), "account-a")
        self.connection.rollback()

        status = self.connection.execute(
            "SELECT status FROM friend_requests WHERE id = %s", (request_id,)
        ).fetchone()[0]
        self.assertEqual(status, "pending")

    def test_user_reporting_enforces_daily_limit_and_rejects_self_reports(self):
        repository = PostgresFriendRepository(self.connection)

        with self.assertRaises(ValueError):
            repository.report_user(
                self.context("account-a"), "account-a", "other", "Self report."
            )

        report_ids = [
            repository.report_user(
                self.context("account-a"), "account-b", "spam", f"Report {index}"
            )
            for index in range(5)
        ]
        self.assertEqual(len(set(report_ids)), 5)
        self.connection.commit()

        with self.assertRaises(ValueError):
            repository.report_user(
                self.context("account-a"), "account-b", "spam", "Sixth report."
            )
        self.connection.rollback()

        saved_count = self.connection.execute(
            "SELECT COUNT(*) FROM friend_reports WHERE reporter_id = %s",
            ("account-a",),
        ).fetchone()[0]
        self.assertEqual(saved_count, 5)

    def test_removing_friend_revokes_existing_game_session_access(self):
        friends = PostgresFriendRepository(self.connection)
        request_id = friends.send_friend_request(
            self.context("account-a"), "account-b"
        )
        self.connection.commit()
        friends.accept_friend_request(self.context("account-b"), request_id)
        self.connection.commit()

        games = PostgresFriendGameRepository(self.connection)
        pending_game_id = games.create_challenge(
            self.context("account-a"), "account-b", "attention_search"
        )
        self.connection.commit()
        active_game_id = games.create_challenge(
            self.context("account-a"), "account-b", "memory_sequence"
        )
        self.connection.commit()
        games.accept_challenge(self.context("account-b"), active_game_id)
        self.connection.commit()

        friends.remove_friend(self.context("account-a"), "account-b")
        self.connection.commit()

        statuses = self.connection.execute(
            """
            SELECT id, status FROM friend_game_sessions
            WHERE id = ANY(%s)
            """,
            ([pending_game_id, active_game_id],),
        ).fetchall()
        self.assertEqual(
            {game_id: status for game_id, status in statuses},
            {
                pending_game_id: "cancelled",
                active_game_id: "cancelled",
            },
        )
        with self.assertRaises(ValueError):
            games.get_session(self.context("account-a"), active_game_id)
        with self.assertRaises(ValueError):
            games.submit_answer(
                self.context("account-a"), active_game_id, "123456"
            )
        with self.assertRaises(ValueError):
            games.submit_answer(
                self.context("account-b"), active_game_id, "123456"
            )
        self.assertEqual(
            games.list_sessions(self.context("account-b")), []
        )

    def test_declined_game_challenge_cannot_be_accepted_or_answered(self):
        friends = PostgresFriendRepository(self.connection)
        request_id = friends.send_friend_request(
            self.context("account-a"), "account-b"
        )
        self.connection.commit()
        friends.accept_friend_request(self.context("account-b"), request_id)
        self.connection.commit()

        games = PostgresFriendGameRepository(self.connection)
        game_id = games.create_challenge(
            self.context("account-a"), "account-b", "attention_search"
        )
        self.connection.commit()
        games.decline_challenge(self.context("account-b"), game_id)
        self.connection.commit()

        self.assertEqual(
            games.get_session(self.context("account-a"), game_id)["status"],
            "declined",
        )
        declined_opponent_view = games.get_session(self.context("account-b"), game_id)
        self.assertEqual(declined_opponent_view["status"], "declined")
        self.assertIsNone(declined_opponent_view["challenge"])
        with self.assertRaises(ValueError):
            games.accept_challenge(self.context("account-b"), game_id)
        with self.assertRaises(ValueError):
            games.submit_answer(self.context("account-a"), game_id, 0)
        self.connection.rollback()

    def test_only_invited_opponent_can_decline_a_pending_challenge(self):
        friends = PostgresFriendRepository(self.connection)
        request_id = friends.send_friend_request(
            self.context("account-a"), "account-b"
        )
        self.connection.commit()
        friends.accept_friend_request(self.context("account-b"), request_id)
        self.connection.commit()

        games = PostgresFriendGameRepository(self.connection)
        game_id = games.create_challenge(
            self.context("account-a"), "account-b", "memory_sequence"
        )
        self.connection.commit()

        with self.assertRaises(ValueError):
            games.decline_challenge(self.context("account-a"), game_id)
        with self.assertRaises(ValueError):
            games.decline_challenge(self.context("account-c"), game_id)
        self.connection.rollback()

        self.assertEqual(
            games.get_session(self.context("account-a"), game_id)["status"],
            "pending",
        )

    def test_game_answers_are_rejected_before_acceptance_and_after_completion(self):
        friends = PostgresFriendRepository(self.connection)
        request_id = friends.send_friend_request(
            self.context("account-a"), "account-b"
        )
        self.connection.commit()
        friends.accept_friend_request(self.context("account-b"), request_id)
        self.connection.commit()

        games = PostgresFriendGameRepository(self.connection)
        game_id = games.create_challenge(
            self.context("account-a"), "account-b", "memory_sequence"
        )
        self.connection.commit()

        with self.assertRaises(ValueError):
            games.submit_answer(self.context("account-a"), game_id, "123456")
        self.connection.rollback()

        games.accept_challenge(self.context("account-b"), game_id)
        self.connection.commit()
        challenge_a = games.get_session(self.context("account-a"), game_id)["challenge"]
        challenge_b = games.get_session(self.context("account-b"), game_id)["challenge"]
        games.submit_answer(
            self.context("account-a"), game_id, challenge_a["sequence"]
        )
        self.connection.commit()
        games.submit_answer(
            self.context("account-b"), game_id, challenge_b["sequence"]
        )
        self.connection.commit()

        self.assertEqual(
            games.get_session(self.context("account-a"), game_id)["status"],
            "completed",
        )
        with self.assertRaises(ValueError):
            games.submit_answer(self.context("account-a"), game_id, "000000")
        self.connection.rollback()

    def test_concurrent_duplicate_game_answers_are_accepted_only_once(self):
        from concurrent.futures import ThreadPoolExecutor
        from threading import Barrier

        friends = PostgresFriendRepository(self.connection)
        request_id = friends.send_friend_request(
            self.context("account-a"), "account-b"
        )
        self.connection.commit()
        friends.accept_friend_request(self.context("account-b"), request_id)
        self.connection.commit()

        games = PostgresFriendGameRepository(self.connection)
        game_id = games.create_challenge(
            self.context("account-a"), "account-b", "memory_sequence"
        )
        self.connection.commit()
        games.accept_challenge(self.context("account-b"), game_id)
        self.connection.commit()
        answer = games.get_session(
            self.context("account-a"), game_id
        )["challenge"]["sequence"]
        # get_session locks both participant accounts; finish this read
        # transaction before starting independent concurrent submissions.
        self.connection.commit()

        barrier = Barrier(2)
        dsn = os.environ["NEUROLENS_TEST_POSTGRES_DSN"]

        def submit():
            connection = psycopg.connect(dsn)
            try:
                connection.execute(
                    sql.SQL("SET search_path TO {}").format(sql.Identifier(self.schema))
                )
                barrier.wait(timeout=10)
                repository = PostgresFriendGameRepository(connection)
                try:
                    score = repository.submit_answer(
                        self.context("account-a"), game_id, answer
                    )
                    connection.commit()
                    return ("accepted", score)
                except ValueError as exc:
                    connection.rollback()
                    return ("rejected", str(exc))
            finally:
                connection.close()

        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(lambda _: submit(), range(2)))

        self.assertEqual(
            sorted(result[0] for result in results),
            ["accepted", "rejected"],
        )
        self.assertEqual(
            self.connection.execute(
                "SELECT challenger_score FROM friend_game_sessions WHERE id = %s",
                (game_id,),
            ).fetchone()[0],
            6,
        )

    def test_concurrent_answers_from_both_players_complete_game_once(self):
        from concurrent.futures import ThreadPoolExecutor
        from threading import Barrier

        friends = PostgresFriendRepository(self.connection)
        request_id = friends.send_friend_request(
            self.context("account-a"), "account-b"
        )
        self.connection.commit()
        friends.accept_friend_request(self.context("account-b"), request_id)
        self.connection.commit()

        games = PostgresFriendGameRepository(self.connection)
        game_id = games.create_challenge(
            self.context("account-a"), "account-b", "memory_sequence"
        )
        self.connection.commit()
        games.accept_challenge(self.context("account-b"), game_id)
        self.connection.commit()

        answer_a = games.get_session(
            self.context("account-a"), game_id
        )["challenge"]["sequence"]
        answer_b = games.get_session(
            self.context("account-b"), game_id
        )["challenge"]["sequence"]
        # Each get_session uses account-first row locks. Release them before
        # the worker connections exercise concurrent submissions.
        self.connection.commit()

        barrier = Barrier(2)
        dsn = os.environ["NEUROLENS_TEST_POSTGRES_DSN"]

        def submit(account_id, answer):
            connection = psycopg.connect(dsn)
            try:
                connection.execute(
                    sql.SQL("SET search_path TO {}").format(sql.Identifier(self.schema))
                )
                barrier.wait(timeout=10)
                repository = PostgresFriendGameRepository(connection)
                score = repository.submit_answer(
                    self.context(account_id), game_id, answer
                )
                connection.commit()
                return score
            finally:
                connection.close()

        with ThreadPoolExecutor(max_workers=2) as pool:
            futures = [
                pool.submit(submit, "account-a", answer_a),
                pool.submit(submit, "account-b", answer_b),
            ]
            scores = [future.result(timeout=15) for future in futures]

        self.assertEqual(scores, [6, 6])
        row = self.connection.execute(
            """
            SELECT status, challenger_score, opponent_score
            FROM friend_game_sessions WHERE id = %s
            """,
            (game_id,),
        ).fetchone()
        self.assertEqual(row, ("completed", 6, 6))

    def test_cross_account_game_session_access_is_denied(self):
        friends = PostgresFriendRepository(self.connection)
        request_id = friends.send_friend_request(self.context("account-a"), "account-b")
        self.connection.commit()
        friends.accept_friend_request(self.context("account-b"), request_id)
        self.connection.commit()
        games = PostgresFriendGameRepository(self.connection)
        game_id = games.create_challenge(
            self.context("account-a"), "account-b", "attention_search"
        )
        self.connection.commit()
        with self.assertRaises(ValueError):
            games.get_session(self.context("account-c"), game_id)


    def test_deactivated_game_participant_cannot_read_or_list_sessions(self):
        friends = PostgresFriendRepository(self.connection)
        request_id = friends.send_friend_request(
            self.context("account-a"), "account-b"
        )
        self.connection.commit()
        friends.accept_friend_request(self.context("account-b"), request_id)
        self.connection.commit()

        games = PostgresFriendGameRepository(self.connection)
        game_id = games.create_challenge(
            self.context("account-a"), "account-b", "memory_sequence"
        )
        self.connection.commit()

        self.connection.execute(
            "UPDATE users SET active = FALSE WHERE id = %s", ("account-b",)
        )
        self.connection.commit()

        with self.assertRaises(ValueError):
            games.get_session(self.context("account-a"), game_id)
        self.connection.rollback()
        self.assertEqual(games.list_sessions(self.context("account-a")), [])

        with self.assertRaises(ValueError):
            games.list_sessions(self.context("account-b"))
        self.connection.rollback()

        row = self.connection.execute(
            "SELECT status FROM friend_game_sessions WHERE id = %s",
            (game_id,),
        ).fetchone()
        self.assertEqual(row[0], "pending")

    def test_nonparticipant_cannot_list_or_read_another_users_game_session(self):
        friends = PostgresFriendRepository(self.connection)
        request_id = friends.send_friend_request(
            self.context("account-a"), "account-b"
        )
        self.connection.commit()
        friends.accept_friend_request(self.context("account-b"), request_id)
        self.connection.commit()

        games = PostgresFriendGameRepository(self.connection)
        game_id = games.create_challenge(
            self.context("account-a"), "account-b", "memory_sequence"
        )
        self.connection.commit()

        outsider = self.context("account-c")
        self.assertEqual(games.list_sessions(outsider), [])
        self.assertEqual(games.list_sessions(outsider, "pending"), [])
        with self.assertRaises(ValueError):
            games.get_session(outsider, game_id)


    def test_first_player_score_does_not_expose_private_opponent_challenge(self):
        friends = PostgresFriendRepository(self.connection)
        request_id = friends.send_friend_request(
            self.context("account-a"), "account-b"
        )
        self.connection.commit()
        friends.accept_friend_request(self.context("account-b"), request_id)
        self.connection.commit()

        games = PostgresFriendGameRepository(self.connection)
        game_id = games.create_challenge(
            self.context("account-a"), "account-b", "memory_sequence"
        )
        self.connection.commit()
        games.accept_challenge(self.context("account-b"), game_id)
        self.connection.commit()

        challenge_a = games.get_session(
            self.context("account-a"), game_id
        )["challenge"]
        challenge_b = games.get_session(
            self.context("account-b"), game_id
        )["challenge"]
        self.assertNotEqual(challenge_a["sequence"], challenge_b["sequence"])

        score_a = games.submit_answer(
            self.context("account-a"), game_id, challenge_a["sequence"]
        )
        self.connection.commit()
        self.assertEqual(score_a, 6)

        view_a = games.get_session(self.context("account-a"), game_id)
        view_b = games.get_session(self.context("account-b"), game_id)
        self.assertEqual(view_a["status"], "active")
        self.assertEqual(view_a["my_score"], 6)
        self.assertIsNone(view_a["friend_score"])
        self.assertEqual(view_a["challenge"], challenge_a)
        self.assertEqual(view_b["status"], "active")
        self.assertIsNone(view_b["my_score"])
        self.assertEqual(view_b["friend_score"], 6)
        self.assertEqual(view_b["challenge"], challenge_b)
        self.assertNotEqual(
            view_b["challenge"]["sequence"],
            view_a["challenge"]["sequence"],
        )

        outsider = self.context("account-c")
        self.assertEqual(games.list_sessions(outsider), [])
        with self.assertRaises(ValueError):
            games.get_session(outsider, game_id)

    def test_first_attention_search_score_preserves_opponent_private_challenge(self):
        friends = PostgresFriendRepository(self.connection)
        request_id = friends.send_friend_request(
            self.context("account-a"), "account-b"
        )
        self.connection.commit()
        friends.accept_friend_request(self.context("account-b"), request_id)
        self.connection.commit()

        games = PostgresFriendGameRepository(self.connection)
        game_id = games.create_challenge(
            self.context("account-a"), "account-b", "attention_search"
        )
        self.connection.commit()
        games.accept_challenge(self.context("account-b"), game_id)
        self.connection.commit()

        challenge_a = games.get_session(
            self.context("account-a"), game_id
        )["challenge"]
        challenge_b = games.get_session(
            self.context("account-b"), game_id
        )["challenge"]
        self.assertNotEqual(challenge_a["target_index"], challenge_b["target_index"])

        score_a = games.submit_answer(
            self.context("account-a"), game_id, challenge_a["target_index"]
        )
        self.connection.commit()
        self.assertEqual(score_a, 1)

        view_a = games.get_session(self.context("account-a"), game_id)
        view_b = games.get_session(self.context("account-b"), game_id)
        self.assertEqual(view_a["status"], "active")
        self.assertEqual(view_a["my_score"], 1)
        self.assertIsNone(view_a["friend_score"])
        self.assertEqual(view_a["challenge"], challenge_a)
        self.assertEqual(view_b["status"], "active")
        self.assertIsNone(view_b["my_score"])
        self.assertEqual(view_b["friend_score"], 1)
        self.assertEqual(view_b["challenge"], challenge_b)
        self.assertNotEqual(
            view_b["challenge"]["target_index"],
            view_a["challenge"]["target_index"],
        )

        outsider = self.context("account-c")
        self.assertEqual(games.list_sessions(outsider), [])
        with self.assertRaises(ValueError):
            games.get_session(outsider, game_id)

    def test_blocked_friend_cannot_decline_existing_game_challenge(self):
        friends = PostgresFriendRepository(self.connection)
        request_id = friends.send_friend_request(
            self.context("account-a"), "account-b"
        )
        self.connection.commit()
        friends.accept_friend_request(self.context("account-b"), request_id)
        self.connection.commit()

        games = PostgresFriendGameRepository(self.connection)
        game_id = games.create_challenge(
            self.context("account-a"), "account-b", "memory_sequence"
        )
        self.connection.commit()

        friends.block_user(self.context("account-a"), "account-b")
        self.connection.commit()

        with self.assertRaises(ValueError):
            games.decline_challenge(self.context("account-b"), game_id)
        self.connection.rollback()
        status = self.connection.execute(
            "SELECT status FROM friend_game_sessions WHERE id = %s",
            (game_id,),
        ).fetchone()[0]
        self.assertEqual(status, "cancelled")


    def test_concurrent_accept_and_block_leave_no_friendship_or_deadlock(self):
        from concurrent.futures import ThreadPoolExecutor
        from threading import Barrier

        repository = PostgresFriendRepository(self.connection)
        request_id = repository.send_friend_request(
            self.context("account-a"), "account-b"
        )
        self.connection.commit()

        barrier = Barrier(2)
        dsn = os.environ["NEUROLENS_TEST_POSTGRES_DSN"]

        def accept_request():
            connection = psycopg.connect(dsn)
            try:
                connection.execute(
                    sql.SQL("SET search_path TO {}").format(sql.Identifier(self.schema))
                )
                barrier.wait(timeout=10)
                try:
                    PostgresFriendRepository(connection).accept_friend_request(
                        self.context("account-b"), request_id
                    )
                    connection.commit()
                    return "accepted"
                except ValueError:
                    connection.rollback()
                    return "rejected"
            finally:
                connection.close()

        def block_account():
            connection = psycopg.connect(dsn)
            try:
                connection.execute(
                    sql.SQL("SET search_path TO {}").format(sql.Identifier(self.schema))
                )
                barrier.wait(timeout=10)
                PostgresFriendRepository(connection).block_user(
                    self.context("account-a"), "account-b"
                )
                connection.commit()
                return "blocked"
            finally:
                connection.close()

        with ThreadPoolExecutor(max_workers=2) as pool:
            accept_future = pool.submit(accept_request)
            block_future = pool.submit(block_account)
            self.assertIn(accept_future.result(timeout=15), ("accepted", "rejected"))
            self.assertEqual(block_future.result(timeout=15), "blocked")

        self.assertEqual(
            self.connection.execute(
                "SELECT COUNT(*) FROM friendships WHERE user_low_id = %s AND user_high_id = %s",
                ("account-a", "account-b"),
            ).fetchone()[0],
            0,
        )
        self.assertEqual(
            self.connection.execute(
                "SELECT COUNT(*) FROM friend_blocks WHERE blocker_id = %s AND blocked_id = %s",
                ("account-a", "account-b"),
            ).fetchone()[0],
            1,
        )

    def test_game_session_read_waits_for_account_block_and_then_denies_access(self):
        import time
        from concurrent.futures import ThreadPoolExecutor
        from threading import Barrier

        friends = PostgresFriendRepository(self.connection)
        request_id = friends.send_friend_request(
            self.context("account-a"), "account-b"
        )
        self.connection.commit()
        friends.accept_friend_request(self.context("account-b"), request_id)
        self.connection.commit()

        games = PostgresFriendGameRepository(self.connection)
        game_id = games.create_challenge(
            self.context("account-a"), "account-b", "memory_sequence"
        )
        self.connection.commit()

        # Hold both account rows while another connection tries to read the
        # challenge. The read must wait, then observe the committed block.
        self.connection.execute(
            """
            SELECT id FROM users
            WHERE id = ANY(%s)
            ORDER BY id
            FOR UPDATE
            """,
            (["account-a", "account-b"],),
        )

        barrier = Barrier(2)
        dsn = os.environ["NEUROLENS_TEST_POSTGRES_DSN"]

        def read_session():
            connection = psycopg.connect(dsn)
            try:
                connection.execute(
                    sql.SQL("SET search_path TO {}").format(sql.Identifier(self.schema))
                )
                barrier.wait(timeout=10)
                try:
                    result = PostgresFriendGameRepository(connection).get_session(
                        self.context("account-a"), game_id
                    )
                    connection.commit()
                    return ("read", result)
                except ValueError:
                    connection.rollback()
                    return ("rejected", None)
            finally:
                connection.close()

        with ThreadPoolExecutor(max_workers=1) as pool:
            future = pool.submit(read_session)
            barrier.wait(timeout=10)
            time.sleep(0.2)
            completed_before_block = future.done()

            friends.block_user(self.context("account-a"), "account-b")
            self.connection.commit()
            outcome, _result = future.result(timeout=15)

        self.assertFalse(completed_before_block)
        self.assertEqual(outcome, "rejected")

    def test_blocked_pending_friend_request_cannot_be_accepted(self):
        friends = PostgresFriendRepository(self.connection)
        request_id = friends.send_friend_request(
            self.context("account-a"), "account-b"
        )
        self.connection.commit()

        friends.block_user(self.context("account-a"), "account-b")
        self.connection.commit()

        with self.assertRaises(ValueError):
            friends.accept_friend_request(self.context("account-b"), request_id)
        self.connection.rollback()

        status = self.connection.execute(
            "SELECT status FROM friend_requests WHERE id = %s",
            (request_id,),
        ).fetchone()[0]
        self.assertEqual(status, "cancelled")
        self.assertEqual(friends.list_friends(self.context("account-a")), [])


if __name__ == "__main__":
    unittest.main()
