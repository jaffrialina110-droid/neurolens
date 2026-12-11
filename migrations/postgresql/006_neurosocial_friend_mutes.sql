-- NeuroSocial PostgreSQL mute controls migration 006.
-- Run only on the dedicated disposable staging database after migration 001.
-- Mutes are directional, private to the muting account, and do not remove friendships.

DO $$
BEGIN
    IF to_regclass(current_schema() || '.users') IS NULL
       OR to_regclass(current_schema() || '.friendships') IS NULL
       OR to_regclass(current_schema() || '.friend_blocks') IS NULL
       OR to_regclass(current_schema() || '.friend_requests') IS NULL THEN
        RAISE EXCEPTION 'Migration 001 and the parent users table are required before migration 006';
    END IF;
END $$;

CREATE TABLE IF NOT EXISTS friend_mutes (
    muter_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    muted_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (muter_id, muted_id),
    CHECK (muter_id <> muted_id)
);

CREATE INDEX IF NOT EXISTS ix_friend_mutes_muted
    ON friend_mutes(muted_id, muter_id);
