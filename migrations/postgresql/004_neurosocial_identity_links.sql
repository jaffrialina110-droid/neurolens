-- NeuroLens PostgreSQL migration 004: explicit legacy-account identity links.
-- Run only after migrations 001-003 on the dedicated staging database.
-- Links are provisioned by an approved server-side/admin process; never accept
-- a user ID supplied by a browser, URL, form, or friend-search request.
-- This migration creates metadata only and does not create or copy user rows.

CREATE TABLE IF NOT EXISTS neurosocial_identity_links (
    identity_provider TEXT NOT NULL
        CHECK (identity_provider = 'legacy_app'),
    external_subject TEXT NOT NULL
        CHECK (length(btrim(external_subject)) BETWEEN 1 AND 128),
    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    status TEXT NOT NULL DEFAULT 'active'
        CHECK (status IN ('active', 'revoked')),
    linked_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    revoked_at TIMESTAMPTZ,
    PRIMARY KEY (identity_provider, external_subject),
    UNIQUE (identity_provider, user_id),
    CHECK (
        (status = 'active' AND revoked_at IS NULL)
        OR (status = 'revoked' AND revoked_at IS NOT NULL)
    )
);

CREATE INDEX IF NOT EXISTS ix_neurosocial_identity_links_active_user
    ON neurosocial_identity_links(user_id)
    WHERE status = 'active';

-- No implicit access for PUBLIC. A DBA must grant runtime SELECT and
-- restricted admin DML explicitly to dedicated database roles.
REVOKE ALL ON neurosocial_identity_links FROM PUBLIC;
