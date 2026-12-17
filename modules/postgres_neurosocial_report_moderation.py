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


def list_pending_reports(connection, limit=50):
    """Return a bounded pending queue through the database authorization function."""
    _validate_connection(connection)
    if type(limit) is not int or not 1 <= limit <= 100:
        raise NeuroSocialReportModerationError("Report queue limit must be between 1 and 100.")
    try:
        rows = connection.execute(
            "SELECT * FROM neurosocial_list_pending_reports(%s)",
            (limit,),
        ).fetchall()
    except Exception as exc:
        if getattr(exc, "sqlstate", None) == "42501":
            raise NeuroSocialReportModerationError(
                "This database role is not authorized to moderate reports."
            ) from exc
        raise
    keys = ("id", "reporter_id", "reported_id", "category", "details", "status", "created_at")
    return [dict(zip(keys, row)) for row in rows]

def review_report(connection, report_id, new_status, rationale):
    """Review a pending report through the atomic database moderation function."""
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
    try:
        row = connection.execute(
            "SELECT report_id, status FROM neurosocial_review_report(%s, %s, %s)",
            (report_id, new_status, rationale.strip()),
        ).fetchone()
    except Exception as exc:
        if getattr(exc, "sqlstate", None) == "42501":
            raise NeuroSocialReportModerationError(
                "This database role is not authorized to moderate reports."
            ) from exc
        if getattr(exc, "sqlstate", None) == "P0002":
            raise NeuroSocialReportModerationError(
                "This report is unavailable or has already been reviewed."
            ) from exc
        raise
    if row is None:
        raise NeuroSocialReportModerationError("The database did not confirm the report review.")
    return {"report_id": row[0], "status": row[1]}
