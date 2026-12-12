-- NeuroLens PostgreSQL migration 008: restricted NeuroSocial report moderation.
-- Apply only to isolated staging after migrations 001-007. A DBA must
-- explicitly allowlist dedicated database login roles for moderation.

CREATE TABLE IF NOT EXISTS neurosocial_report_moderators (
    db_role NAME PRIMARY KEY,
    active BOOLEAN NOT NULL DEFAULT TRUE,
    added_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    added_by NAME NOT NULL DEFAULT session_user
);

CREATE TABLE IF NOT EXISTS neurosocial_report_moderation_audit (
    audit_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    report_id TEXT NOT NULL,
    reporter_id TEXT NOT NULL,
    reported_id TEXT NOT NULL,
    previous_status TEXT NOT NULL CHECK (previous_status IN ('pending', 'reviewed', 'dismissed', 'actioned')),
    new_status TEXT NOT NULL CHECK (new_status IN ('reviewed', 'dismissed', 'actioned')),
    moderator_db_role NAME NOT NULL,
    rationale TEXT NOT NULL CHECK (length(btrim(rationale)) BETWEEN 1 AND 500),
    occurred_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE OR REPLACE FUNCTION neurosocial_reject_report_moderation_audit_mutation()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
BEGIN
    RAISE EXCEPTION 'NeuroSocial report moderation audit records are append-only';
END;
$$;

DROP TRIGGER IF EXISTS trg_neurosocial_report_moderation_audit_immutable
    ON neurosocial_report_moderation_audit;
CREATE TRIGGER trg_neurosocial_report_moderation_audit_immutable
    BEFORE UPDATE OR DELETE ON neurosocial_report_moderation_audit
    FOR EACH ROW EXECUTE FUNCTION neurosocial_reject_report_moderation_audit_mutation();

REVOKE ALL ON neurosocial_report_moderators FROM PUBLIC;
REVOKE ALL ON neurosocial_report_moderation_audit FROM PUBLIC;
REVOKE ALL ON SEQUENCE neurosocial_report_moderation_audit_audit_id_seq FROM PUBLIC;
REVOKE ALL ON FUNCTION neurosocial_reject_report_moderation_audit_mutation() FROM PUBLIC;
