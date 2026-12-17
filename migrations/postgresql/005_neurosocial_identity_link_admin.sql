-- NeuroLens PostgreSQL migration 005: controlled, auditable identity-link administration.
-- Apply only to the isolated staging database after migrations 001-004.
-- A DBA must explicitly allowlist dedicated database login roles. No application
-- user, browser identity, username, or email is automatically trusted.

CREATE TABLE IF NOT EXISTS neurosocial_identity_link_admins (
    db_role NAME PRIMARY KEY,
    active BOOLEAN NOT NULL DEFAULT TRUE,
    added_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    added_by NAME NOT NULL DEFAULT session_user
);

CREATE TABLE IF NOT EXISTS neurosocial_identity_link_audit (
    audit_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    event_type TEXT NOT NULL CHECK (event_type IN ('linked', 'revoked')),
    identity_provider TEXT NOT NULL CHECK (identity_provider = 'legacy_app'),
    external_subject TEXT NOT NULL,
    user_id TEXT NOT NULL,
    actor_db_role NAME NOT NULL,
    approval_reference TEXT NOT NULL CHECK (length(btrim(approval_reference)) BETWEEN 1 AND 200),
    verification_method TEXT NOT NULL CHECK (length(btrim(verification_method)) BETWEEN 1 AND 200),
    occurred_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- Audit records are append-only for ordinary database roles.
CREATE OR REPLACE FUNCTION neurosocial_reject_identity_audit_mutation()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
BEGIN
    RAISE EXCEPTION 'NeuroSocial identity-link audit records are append-only';
END;
$$;

DROP TRIGGER IF EXISTS trg_neurosocial_identity_audit_immutable
    ON neurosocial_identity_link_audit;
CREATE TRIGGER trg_neurosocial_identity_audit_immutable
    BEFORE UPDATE OR DELETE ON neurosocial_identity_link_audit
    FOR EACH ROW EXECUTE FUNCTION neurosocial_reject_identity_audit_mutation();

REVOKE ALL ON neurosocial_identity_link_admins FROM PUBLIC;
REVOKE ALL ON neurosocial_identity_link_audit FROM PUBLIC;
REVOKE ALL ON SEQUENCE neurosocial_identity_link_audit_audit_id_seq FROM PUBLIC;
REVOKE ALL ON FUNCTION neurosocial_reject_identity_audit_mutation() FROM PUBLIC;
