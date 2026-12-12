"""Real PostgreSQL login-role tests for database-enforced report moderation."""

import os
from pathlib import Path
import secrets
import unittest
import uuid

try:
    import psycopg
    from psycopg import sql
    from psycopg.conninfo import conninfo_to_dict
except ImportError:  # pragma: no cover - configured CI installs psycopg
    psycopg = None
    sql = None
    conninfo_to_dict = None

from modules.postgres_neurosocial_report_moderation import (
    NeuroSocialReportModerationError,
    list_pending_reports,
    review_report,
)

ROOT = Path(__file__).resolve().parents[1]
MIGRATIONS = tuple(
    ROOT / f"migrations/postgresql/{name}"
    for name in (
        "001_neurosocial_friend_graph.sql",
        "002_neurosocial_friend_games.sql",
        "003_neurosocial_blocked_game_cancellation.sql",
        "004_neurosocial_identity_links.sql",
        "005_neurosocial_identity_link_admin.sql",
        "006_neurosocial_friend_mutes.sql",
        "007_neurosocial_friend_game_integrity.sql",
        "008_neurosocial_report_moderation.sql",
        "009_neurosocial_report_moderation_functions.sql",
    )
)


@unittest.skipUnless(
    os.environ.get("NEUROLENS_TEST_POSTGRES_DSN") and psycopg,
    "Set NEUROLENS_TEST_POSTGRES_DSN and install psycopg for PostgreSQL role tests.",
)
class PostgreSQLModeratorLoginRoleTests(unittest.TestCase):
    def setUp(self):
        self.dsn = os.environ["NEUROLENS_TEST_POSTGRES_DSN"]
        self.admin = psycopg.connect(self.dsn, autocommit=True)
        self.schema = "nl_mod_test_" + uuid.uuid4().hex
        self.migration_owner = "nl_mod_migrator_" + uuid.uuid4().hex[:16]
        self.moderator_role = "nl_mod_login_" + uuid.uuid4().hex[:12]
        self.denied_role = "nl_denied_login_" + uuid.uuid4().hex[:12]
        self.moderator_password = secrets.token_urlsafe(24)
        self.denied_password = secrets.token_urlsafe(24)
        self.connections = []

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
        for role, password in (
            (self.moderator_role, self.moderator_password),
            (self.denied_role, self.denied_password),
        ):
            self.admin.execute(
                sql.SQL(
                    "CREATE ROLE {} LOGIN NOINHERIT NOSUPERUSER NOCREATEDB "
                    "NOCREATEROLE NOREPLICATION NOBYPASSRLS PASSWORD {}"
                ).format(sql.Identifier(role), sql.Literal(password))
            )

        self.owner_connection = psycopg.connect(self.dsn)
        self.owner_connection.execute(
            sql.SQL("SET search_path TO {}").format(sql.Identifier(self.schema))
        )
        self.owner_connection.execute(
            sql.SQL("SET ROLE {}").format(sql.Identifier(self.migration_owner))
        )
        self.owner_connection.execute(
            """
            CREATE TABLE users (
                id TEXT PRIMARY KEY,
                active BOOLEAN NOT NULL DEFAULT TRUE,
                username TEXT NOT NULL,
                display_name TEXT NOT NULL
            )
            """
        )
        self.owner_connection.execute(
            """
            INSERT INTO users(id, username, display_name)
            VALUES ('account-a', 'alpha', 'Alpha'), ('account-b', 'bravo', 'Bravo')
            """
        )
        for migration in MIGRATIONS:
            self.owner_connection.execute(migration.read_text(encoding="utf-8"))
        self.owner_connection.commit()
        self.owner_connection.execute("RESET ROLE")
        self.owner_connection.commit()

        for role in (self.moderator_role, self.denied_role):
            self.admin.execute(
                sql.SQL("GRANT USAGE ON SCHEMA {} TO {}").format(
                    sql.Identifier(self.schema), sql.Identifier(role)
                )
            )
            for signature in (
                "neurosocial_list_pending_reports(integer)",
                "neurosocial_review_report(text, text, text)",
            ):
                self.admin.execute(
                    sql.SQL("GRANT EXECUTE ON FUNCTION {}.{} TO {}").format(
                        sql.Identifier(self.schema),
                        sql.SQL(signature),
                        sql.Identifier(role),
                    )
                )

        self.admin.execute(
            sql.SQL(
                "INSERT INTO {}.neurosocial_report_moderators (db_role) VALUES (%s)"
            ).format(sql.Identifier(self.schema)),
            (self.moderator_role,),
        )

    def tearDown(self):
        for connection in getattr(self, "connections", []):
            connection.rollback()
            connection.close()
        if getattr(self, "owner_connection", None):
            self.owner_connection.rollback()
            self.owner_connection.close()
        if getattr(self, "admin", None):
            self.admin.execute(
                sql.SQL("DROP SCHEMA IF EXISTS {} CASCADE").format(sql.Identifier(self.schema))
            )
            for role in (
                self.moderator_role,
                self.denied_role,
                self.migration_owner,
            ):
                self.admin.execute(
                    sql.SQL("DROP ROLE IF EXISTS {}").format(sql.Identifier(role))
                )
            self.admin.close()

    def connect_as(self, role, password):
        params = conninfo_to_dict(self.dsn)
        params["user"] = role
        params["password"] = password
        connection = psycopg.connect(**params)
        connection.execute(
            sql.SQL("SET search_path TO {}").format(sql.Identifier(self.schema))
        )
        # Persist the isolated schema setting so a later rollback of a denied
        # statement cannot reset search_path to the database default schema.
        connection.commit()
        self.connections.append(connection)
        return connection

    def seed_report(self, report_id):
        self.admin.execute(
            sql.SQL(
                """
                INSERT INTO {}.friend_reports
                    (id, reporter_id, reported_id, category, details)
                VALUES (%s, 'account-a', 'account-b', 'harassment', 'synthetic test report')
                """
            ).format(sql.Identifier(self.schema)),
            (report_id,),
        )

    def test_allowlisted_login_can_moderate_but_cannot_write_tables_directly(self):
        report_id = "real-moderator-login-report"
        self.seed_report(report_id)
        moderator = self.connect_as(self.moderator_role, self.moderator_password)

        queue = list_pending_reports(moderator)
        self.assertIn(report_id, [item["id"] for item in queue])
        result = review_report(
            moderator, report_id, "actioned", "Reviewed by isolated moderator login."
        )
        self.assertEqual(result, {"report_id": report_id, "status": "actioned"})
        moderator.commit()

        for statement, params in (
            (
                f"UPDATE {self.schema}.friend_reports SET status = 'dismissed' WHERE id = %s",
                (report_id,),
            ),
            (
                f"INSERT INTO {self.schema}.neurosocial_report_moderation_audit "
                "(report_id, reporter_id, reported_id, previous_status, new_status, "
                "moderator_db_role, rationale) VALUES (%s, 'account-a', 'account-b', "
                "'pending', 'actioned', %s, 'direct write attempt')",
                (report_id, self.moderator_role),
            ),
            (f"TRUNCATE {self.schema}.neurosocial_report_moderation_audit", ()),
        ):
            with self.assertRaises(psycopg.errors.InsufficientPrivilege):
                moderator.execute(statement, params)
            moderator.rollback()

        audit = self.admin.execute(
            sql.SQL(
                "SELECT new_status, moderator_db_role FROM {}.neurosocial_report_moderation_audit "
                "WHERE report_id = %s"
            ).format(sql.Identifier(self.schema)),
            (report_id,),
        ).fetchone()
        self.assertEqual(audit, ("actioned", self.moderator_role))

    def test_non_allowlisted_login_cannot_read_queue_or_review_report(self):
        report_id = "non-allowlisted-login-report"
        self.seed_report(report_id)
        denied = self.connect_as(self.denied_role, self.denied_password)

        with self.assertRaises(NeuroSocialReportModerationError):
            list_pending_reports(denied)
        denied.rollback()

        with self.assertRaises(NeuroSocialReportModerationError):
            review_report(denied, report_id, "dismissed", "Unauthorized role test.")
        denied.rollback()

        status = self.admin.execute(
            sql.SQL("SELECT status FROM {}.friend_reports WHERE id = %s").format(
                sql.Identifier(self.schema)
            ),
            (report_id,),
        ).fetchone()[0]
        self.assertEqual(status, "pending")


if __name__ == "__main__":
    unittest.main()
