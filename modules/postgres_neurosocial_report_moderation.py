"""Restricted, auditable moderation actions for NeuroSocial user reports.

Use only from a server-side moderation workflow with a dedicated PostgreSQL
login role explicitly allowlisted by a DBA. Never expose this module directly
to ordinary users or the browser. The caller owns the transaction and must
commit on success or roll back on failure.
"""


class NeuroSocialReportModerationError(PermissionError):
    """Raised when report moderation is invalid or unauthorized."""


def _validate_connection(connection):
    if (
        connection is None
        or not callable(getattr(connection, "execute", None))
        or getattr(connection, "autocommit", None) is not False
    ):
        raise NeuroSocialReportModerationError(
            "A moderation connection with caller-managed transactions is required."
        )


def _moderator_role(connection):
    row = connection.execute("SELECT session_user").fetchone()
    if not row or type(row[0]) is not str or not row[0]:
        raise NeuroSocialReportModerationError("The database moderator could not be verified.")
    role = row[0]
    allowed = connection.execute(
        """
        SELECT 1 FROM neurosocial_report_moderators
        WHERE db_role = %s AND active IS TRUE
        """,
        (role,),
    ).fetchone()
    if allowed is None:
        raise NeuroSocialReportModerationError(
            "This database role is not authorized to moderate reports."
        )
    return role


def list_pending_reports(connection, limit=50):
    """Return a bounded pending queue to an allowlisted moderator only."""
    _validate_connection(connection)
    _moderator_role(connection)
    if type(limit) is not int or not 1 <= limit <= 100:
        raise NeuroSocialReportModerationError("Report queue limit must be between 1 and 100.")
    rows = connection.execute(
        """
        SELECT id, reporter_id, reported_id, category, details, status, created_at
        FROM friend_reports
        WHERE status = 'pending'
        ORDER BY created_at, id
        LIMIT %s
        """,
        (limit,),
    ).fetchall()
    keys = ("id", "reporter_id", "reported_id", "category", "details", "status", "created_at")
    return [dict(zip(keys, row)) for row in rows]


def review_report(connection, report_id, new_status, rationale):
    """Transition one pending report and append an immutable moderation audit event."""
    if type(report_id) is not str or not report_id or report_id != report_id.strip() or len(report_id) > 128:
        raise NeuroSocialReportModerationError("A valid report ID is required.")
    if type(new_status) is not str or new_status not in {"reviewed", "dismissed", "actioned"}:
        raise NeuroSocialReportModerationError("Choose an available moderation outcome.")
    if (
        type(rationale) is not str
        or not rationale.strip()
        or len(rationale.strip()) > 500
    ):
        raise NeuroSocialReportModerationError(
            "A moderation rationale of 1 to 500 characters is required."
        )

    _validate_connection(connection)
    moderator = _moderator_role(connection)
    row = connection.execute(
        """
        SELECT reporter_id, reported_id, status
        FROM friend_reports
        WHERE id = %s
        FOR UPDATE
        """,
        (report_id,),
    ).fetchone()
    if row is None or row[2] != "pending":
        raise NeuroSocialReportModerationError(
            "This report is unavailable or has already been reviewed."
        )
    reporter_id, reported_id, previous_status = row
    connection.execute(
        """
        UPDATE friend_reports
        SET status = %s
        WHERE id = %s AND status = 'pending'
        """,
        (new_status, report_id),
    )
    connection.execute(
        """
        INSERT INTO neurosocial_report_moderation_audit
            (report_id, reporter_id, reported_id, previous_status,
             new_status, moderator_db_role, rationale)
        VALUES (%s, %s, %s, %s, %s, %s, %s)
        """,
        (
            report_id, reporter_id, reported_id, previous_status,
            new_status, moderator, rationale.strip(),
        ),
    )
    return {"report_id": report_id, "status": new_status}
