-- NeuroSocial PostgreSQL mini-game integrity hardening migration 007.
-- Apply after migrations 001-006 on the dedicated staging database.
-- Fails closed if existing rows do not satisfy the stronger invariants.

DO $$
BEGIN
    IF to_regclass(current_schema() || '.friend_game_sessions') IS NULL THEN
        RAISE EXCEPTION 'Migration 002 friend_game_sessions table is required before migration 007';
    END IF;
END $$;

ALTER TABLE friend_game_sessions
    ALTER COLUMN opponent_challenge_data SET NOT NULL;

ALTER TABLE friend_game_sessions
    ADD CONSTRAINT friend_game_sessions_challenge_payloads_object_check
    CHECK (
        jsonb_typeof(challenge_data) = 'object'
        AND jsonb_typeof(opponent_challenge_data) = 'object'
    );

ALTER TABLE friend_game_sessions
    ADD CONSTRAINT friend_game_sessions_completed_scores_check
    CHECK (
        (status = 'completed'
         AND challenger_score IS NOT NULL
         AND opponent_score IS NOT NULL)
        OR
        (status <> 'completed'
         AND NOT (challenger_score IS NOT NULL AND opponent_score IS NOT NULL))
    );
