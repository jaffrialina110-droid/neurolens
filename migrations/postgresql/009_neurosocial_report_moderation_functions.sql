-- NeuroLens PostgreSQL migration 009: enforce report moderation through
-- SECURITY DEFINER functions. Apply only after migration 008 on isolated staging.
--
-- Functions are created in the current schema. Their search_path is pinned to
-- pg_catalog plus that trusted schema, and all protected tables are schema-
-- qualified. The migration executor/function owner must be a trusted, non-login
-- migration owner with the required table privileges.

DO $migration$
DECLARE
    trusted_schema name := current_schema();
BEGIN
    IF trusted_schema IS NULL THEN
        RAISE EXCEPTION 'Migration 009 requires an explicitly selected target schema';
    END IF;

    IF NOT EXISTS (
        SELECT 1
        FROM pg_catalog.pg_roles AS migration_owner
        WHERE migration_owner.rolname = current_user
          AND migration_owner.rolsuper IS FALSE
          AND migration_owner.rolbypassrls IS FALSE
          AND migration_owner.rolcanlogin IS FALSE
          AND migration_owner.rolcreatedb IS FALSE
          AND migration_owner.rolcreaterole IS FALSE
          AND migration_owner.rolreplication IS FALSE
    ) THEN
        RAISE EXCEPTION
            'Migration 009 must run as a dedicated NOLOGIN, non-superuser, non-BYPASSRLS migration owner';
    END IF;

    EXECUTE format($ddl$
        CREATE FUNCTION %I.neurosocial_list_pending_reports(p_limit integer DEFAULT 50)
        RETURNS TABLE (
            id text,
            reporter_id text,
            reported_id text,
            category text,
            details text,
            status text,
            created_at timestamptz
        )
        LANGUAGE plpgsql
        SECURITY DEFINER
        SET search_path = pg_catalog, %I
        AS $function$
        BEGIN
            IF p_limit IS NULL OR p_limit < 1 OR p_limit > 100 THEN
                RAISE EXCEPTION 'Report queue limit must be between 1 and 100'
                    USING ERRCODE = '22023';
            END IF;

            IF NOT EXISTS (
                SELECT 1
                FROM %I.neurosocial_report_moderators AS moderator
                WHERE moderator.db_role = session_user::name
                  AND moderator.active IS TRUE
            ) THEN
                RAISE EXCEPTION 'Database role is not authorized to moderate reports'
                    USING ERRCODE = '42501';
            END IF;

            RETURN QUERY
            SELECT report.id, report.reporter_id, report.reported_id,
                   report.category, report.details, report.status, report.created_at
            FROM %I.friend_reports AS report
            WHERE report.status = 'pending'
            ORDER BY report.created_at, report.id
            LIMIT p_limit;
        END;
        $function$;
    $ddl$, trusted_schema, trusted_schema, trusted_schema, trusted_schema);

    EXECUTE format($ddl$
        CREATE FUNCTION %I.neurosocial_review_report(
            p_report_id text,
            p_new_status text,
            p_rationale text
        )
        RETURNS TABLE (report_id text, status text)
        LANGUAGE plpgsql
        SECURITY DEFINER
        SET search_path = pg_catalog, %I
        AS $function$
        DECLARE
            v_reporter_id text;
            v_reported_id text;
            v_previous_status text;
        BEGIN
            IF p_report_id IS NULL OR length(p_report_id) < 1
               OR length(p_report_id) > 128
               OR p_report_id <> btrim(p_report_id) THEN
                RAISE EXCEPTION 'A valid report ID is required'
                    USING ERRCODE = '22023';
            END IF;

            IF p_new_status IS NULL
               OR p_new_status NOT IN ('reviewed', 'dismissed', 'actioned') THEN
                RAISE EXCEPTION 'Choose an available moderation outcome'
                    USING ERRCODE = '22023';
            END IF;

            IF p_rationale IS NULL OR length(btrim(p_rationale)) < 1
               OR length(btrim(p_rationale)) > 500 THEN
                RAISE EXCEPTION 'A moderation rationale of 1 to 500 characters is required'
                    USING ERRCODE = '22023';
            END IF;

            IF NOT EXISTS (
                SELECT 1
                FROM %I.neurosocial_report_moderators AS moderator
                WHERE moderator.db_role = session_user::name
                  AND moderator.active IS TRUE
            ) THEN
                RAISE EXCEPTION 'Database role is not authorized to moderate reports'
                    USING ERRCODE = '42501';
            END IF;

            SELECT report.reporter_id, report.reported_id, report.status
              INTO v_reporter_id, v_reported_id, v_previous_status
            FROM %I.friend_reports AS report
            WHERE report.id = p_report_id
            FOR UPDATE;

            IF NOT FOUND OR v_previous_status <> 'pending' THEN
                RAISE EXCEPTION 'Report is unavailable or has already been reviewed'
                    USING ERRCODE = 'P0002';
            END IF;

            UPDATE %I.friend_reports AS report
               SET status = p_new_status
             WHERE report.id = p_report_id
               AND report.status = 'pending';

            IF NOT FOUND THEN
                RAISE EXCEPTION 'Report is unavailable or has already been reviewed'
                    USING ERRCODE = 'P0002';
            END IF;

            INSERT INTO %I.neurosocial_report_moderation_audit
                (report_id, reporter_id, reported_id, previous_status,
                 new_status, moderator_db_role, rationale)
            VALUES
                (p_report_id, v_reporter_id, v_reported_id, v_previous_status,
                 p_new_status, session_user::name, btrim(p_rationale));

            RETURN QUERY SELECT p_report_id, p_new_status;
        END;
        $function$;
    $ddl$, trusted_schema, trusted_schema, trusted_schema,
          trusted_schema, trusted_schema, trusted_schema);

    EXECUTE format(
        'REVOKE ALL ON FUNCTION %I.neurosocial_list_pending_reports(integer) FROM PUBLIC',
        trusted_schema
    );
    EXECUTE format(
        'REVOKE ALL ON FUNCTION %I.neurosocial_review_report(text, text, text) FROM PUBLIC',
        trusted_schema
    );
END
$migration$;

REVOKE ALL ON neurosocial_report_moderators FROM PUBLIC;
REVOKE ALL ON neurosocial_report_moderation_audit FROM PUBLIC;
REVOKE ALL ON SEQUENCE neurosocial_report_moderation_audit_audit_id_seq FROM PUBLIC;
