-- NeuroSocial PostgreSQL schema migration 001.
-- PRECONDITIONS: run only on a dedicated, disposable staging database after
-- verifying the existing users table contract. Never run against production.
-- This migration creates tables only; it does not copy or alter user records.
--
-- Required parent table contract:
--   users.id          TEXT / VARCHAR primary key
--   users.active      BOOLEAN NOT NULL
--   users.username    TEXT / VARCHAR
--   users.display_name TEXT / VARCHAR
--
-- The migration fails closed if the required parent columns/types are absent.

DO $$
DECLARE
    id_type text;
    active_type text;
BEGIN
    SELECT data_type INTO id_type
      FROM information_schema.columns
     WHERE table_schema = current_schema()
       AND table_name = 'users' AND column_name = 'id';
    SELECT data_type INTO active_type
      FROM information_schema.columns
     WHERE table_schema = current_schema()
       AND table_name = 'users' AND column_name = 'active';

    IF id_type IS NULL OR active_type IS NULL
       OR id_type NOT IN ('text', 'character varying', 'character')
       OR active_type <> 'boolean'
       OR NOT EXISTS (
           SELECT 1 FROM information_schema.columns
            WHERE table_schema = current_schema()
              AND table_name = 'users' AND column_name = 'username'
       )
       OR NOT EXISTS (
           SELECT 1 FROM information_schema.columns
            WHERE table_schema = current_schema()
              AND table_name = 'users' AND column_name = 'display_name'
       ) THEN
        RAISE EXCEPTION 'NeuroSocial migration requires users(id text, active boolean, username, display_name); no changes applied';
    END IF;
END $$;

CREATE TABLE IF NOT EXISTS friend_request_preferences (
    user_id TEXT PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
    allow_requests BOOLEAN NOT NULL DEFAULT TRUE,
    discoverable BOOLEAN NOT NULL DEFAULT FALSE,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS friend_requests (
    id TEXT PRIMARY KEY,
    requester_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    recipient_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    status TEXT NOT NULL DEFAULT 'pending'
        CHECK (status IN ('pending', 'accepted', 'declined', 'cancelled')),
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CHECK (requester_id <> recipient_id)
);

CREATE UNIQUE INDEX IF NOT EXISTS uq_friend_request_pending_direction
    ON friend_requests(requester_id, recipient_id)
    WHERE status = 'pending';

CREATE TABLE IF NOT EXISTS friend_request_events (
    id TEXT PRIMARY KEY,
    requester_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    recipient_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS ix_friend_request_events_recent
    ON friend_request_events(requester_id, created_at);

CREATE TABLE IF NOT EXISTS friend_reports (
    id TEXT PRIMARY KEY,
    reporter_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    reported_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    category TEXT NOT NULL
        CHECK (category IN ('spam', 'harassment', 'impersonation', 'inappropriate_content', 'other')),
    details TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'pending'
        CHECK (status IN ('pending', 'reviewed', 'dismissed', 'actioned')),
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CHECK (reporter_id <> reported_id)
);

CREATE TABLE IF NOT EXISTS friendships (
    user_low_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    user_high_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY(user_low_id, user_high_id),
    CHECK (user_low_id < user_high_id)
);

CREATE TABLE IF NOT EXISTS friend_blocks (
    blocker_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    blocked_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY(blocker_id, blocked_id),
    CHECK (blocker_id <> blocked_id)
);
