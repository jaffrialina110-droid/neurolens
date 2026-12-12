-- NeuroSocial PostgreSQL mini-game schema migration 002.
-- Run only after guarded migration 001 on a dedicated disposable staging DB.
-- This migration creates an isolated table; it does not alter user records.

DO $$
BEGIN
    IF to_regclass(current_schema() || '.users') IS NULL
       OR to_regclass(current_schema() || '.friendships') IS NULL
       OR to_regclass(current_schema() || '.friend_blocks') IS NULL THEN
        RAISE EXCEPTION 'Migrations 001 and the parent users table are required before migration 002';
    END IF;
END $$;

CREATE TABLE IF NOT EXISTS friend_game_sessions (
    id TEXT PRIMARY KEY,
    challenger_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    opponent_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    game_type TEXT NOT NULL
        CHECK (game_type IN ('memory_sequence', 'attention_search')),
    status TEXT NOT NULL DEFAULT 'pending'
        CHECK (status IN ('pending', 'active', 'completed', 'declined')),
    challenge_data JSONB NOT NULL,
    opponent_challenge_data JSONB NOT NULL,
    challenger_score INTEGER,
    opponent_score INTEGER,
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CHECK (challenger_id <> opponent_id),
    CHECK (challenger_score IS NULL OR challenger_score >= 0),
    CHECK (opponent_score IS NULL OR opponent_score >= 0)
);

CREATE INDEX IF NOT EXISTS ix_friend_game_participants
    ON friend_game_sessions(challenger_id, opponent_id, created_at DESC);

CREATE INDEX IF NOT EXISTS ix_friend_game_pending_opponent
    ON friend_game_sessions(opponent_id, created_at DESC)
    WHERE status = 'pending';
