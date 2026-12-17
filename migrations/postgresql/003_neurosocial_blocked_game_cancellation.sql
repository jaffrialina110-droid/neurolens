-- NeuroSocial PostgreSQL mini-game cancellation migration 003.
-- Blocking either participant cancels pending and active challenges.
-- Apply only after guarded migrations 001 and 002 on the dedicated staging DB.

DO $$
BEGIN
    IF to_regclass(current_schema() || '.friend_game_sessions') IS NULL THEN
        RAISE EXCEPTION 'Migration 002 friend_game_sessions table is required before migration 003';
    END IF;
END $$;

ALTER TABLE friend_game_sessions
    DROP CONSTRAINT IF EXISTS friend_game_sessions_status_check;

ALTER TABLE friend_game_sessions
    ADD CONSTRAINT friend_game_sessions_status_check
    CHECK (status IN ('pending', 'active', 'completed', 'declined', 'cancelled'));

CREATE INDEX IF NOT EXISTS ix_friend_game_cancelled_participants
    ON friend_game_sessions(challenger_id, opponent_id, updated_at DESC)
    WHERE status = 'cancelled';
