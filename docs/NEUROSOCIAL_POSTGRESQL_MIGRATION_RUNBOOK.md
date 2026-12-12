# NeuroSocial PostgreSQL staging migrations

**Status: isolated code and CI integration tests only.** GitHub Actions uses a disposable PostgreSQL service to exercise migrations and synthetic-account tests. No hosted PostgreSQL provider has been selected or connected, and no persistent staging database has been migrated. Do not describe NeuroSocial as hosted-ready or app-integrated.

## Safety boundary

- Use only a newly provisioned, dedicated, disposable staging database.
- Never point these migrations at production, the current live app database, or a database containing real user records.
- Do not copy production users, journal entries, private journey/vault content, credentials, or secrets into staging.
- Keep the connection URL in the host's secret manager. Never commit it, print it, place it in browser/client state, or include it in logs.
- A database name containing the word `staging` is not proof of isolation. Verify provider project ID, host, database, owner, network policy, and backup target independently before running anything.
- Run only after a reviewer confirms the exact target and the expected schema.

## Migration order

1. Provision an empty staging database and establish its approved parent `users` table through a separately reviewed staging-only setup.
2. Verify the parent table has:
   - `id`: text/varchar primary key
   - `active`: boolean
   - `username`: text/varchar
   - `display_name`: text/varchar
3. Run `001_neurosocial_friend_graph.sql`.
4. Review the created friend graph tables and indexes.
5. Run `002_neurosocial_friend_games.sql`.
6. Run `003_neurosocial_blocked_game_cancellation.sql` and verify cancelled-game status constraints and indexes.
7. Run `004_neurosocial_identity_links.sql` and verify explicit identity-link uniqueness, revocation constraints, and the `REVOKE ALL ... FROM PUBLIC` statement.
8. Run `005_neurosocial_identity_link_admin.sql` and verify the database-role allowlist, append-only audit trigger, and PUBLIC revocations. This migration deliberately does not create login roles or grant application/admin privileges; the DBA applies the reviewed least-privilege grants in steps 13–16 only after confirming the dedicated roles and schema ownership.
9. Run `006_neurosocial_friend_mutes.sql` and verify the directional mute table, account foreign keys, self-mute constraint, and reverse-lookup index. This migration does not remove or modify existing friendships or requests.
10. Run `007_neurosocial_friend_game_integrity.sql`. It requires both participant-specific challenge payloads to be non-null JSON objects and enforces that completed games have both scores while non-completed games cannot have both scores. It fails closed if existing rows violate these invariants.
11. Run `008_neurosocial_report_moderation.sql` and verify the dedicated moderator allowlist, report moderation audit table, append-only trigger, and PUBLIC revocations.
12. Run `009_neurosocial_report_moderation_functions.sql`. Verify both SECURITY DEFINER functions, pinned trusted search_path, schema-qualified table references, active session_user allowlist checks, bounded queue, atomic status-plus-audit transaction, and PUBLIC EXECUTE revocations. The migration executor must be a trusted non-login migration owner with the required table privileges.
13. A DBA must create/enable two separate, dedicated login roles: one runtime role for the application and one identity-administrator role. Neither role may own the schema/tables or inherit privileges from a broad owner/admin role. Do not use the migration-owner login for application traffic.
14. Before provisioning any mapping, a DBA must explicitly insert only the dedicated administrator login role into `neurosocial_identity_link_admins`. Never allowlist the ordinary application/runtime role.
15. Grant the runtime role read-only access to only the identity-link columns required by the resolver:
   ```sql
   GRANT SELECT (identity_provider, external_subject, user_id, status)
       ON neurosocial_identity_links TO neurosocial_runtime;
   ```
   Do not grant INSERT, UPDATE, DELETE, TRUNCATE, REFERENCES, or TRIGGER on this table to the runtime role.
16. Grant only the minimum permissions needed by the admin module. Example role names below are placeholders and must be replaced with the approved dedicated login roles:
   ```sql
   GRANT SELECT (id, active) ON users TO neurosocial_identity_admin;
   GRANT SELECT ON neurosocial_identity_link_admins TO neurosocial_identity_admin;
   GRANT SELECT (identity_provider, external_subject, user_id, status)
       ON neurosocial_identity_links TO neurosocial_identity_admin;
   GRANT INSERT (identity_provider, external_subject, user_id)
       ON neurosocial_identity_links TO neurosocial_identity_admin;
   GRANT UPDATE (status, revoked_at)
       ON neurosocial_identity_links TO neurosocial_identity_admin;
   GRANT INSERT ON neurosocial_identity_link_audit TO neurosocial_identity_admin;
   GRANT USAGE ON SEQUENCE neurosocial_identity_link_audit_audit_id_seq
       TO neurosocial_identity_admin;
   ```
   The sequence grant is required for the audit table's generated identity value. The DBA—not the admin module—must manage the allowlist. Do not grant the admin role DDL, user-table write, audit UPDATE/DELETE, or broad access to private user data. Do not grant either role table ownership.
17. Verify effective privileges for both login roles, including inherited role memberships, before enabling application traffic:
   ```sql
   SELECT
       has_column_privilege('neurosocial_runtime', 'neurosocial_identity_links', 'identity_provider', 'SELECT') AS runtime_can_read_provider,
       has_column_privilege('neurosocial_runtime', 'neurosocial_identity_links', 'external_subject', 'SELECT') AS runtime_can_read_subject,
       has_column_privilege('neurosocial_runtime', 'neurosocial_identity_links', 'user_id', 'SELECT') AS runtime_can_read_user_id,
       has_column_privilege('neurosocial_runtime', 'neurosocial_identity_links', 'status', 'SELECT') AS runtime_can_read_status,
       has_table_privilege('neurosocial_runtime', 'neurosocial_identity_links', 'INSERT') AS runtime_can_insert,
       has_table_privilege('neurosocial_runtime', 'neurosocial_identity_links', 'UPDATE') AS runtime_can_update,
       has_table_privilege('neurosocial_runtime', 'neurosocial_identity_links', 'DELETE') AS runtime_can_delete,
       has_table_privilege('neurosocial_runtime', 'neurosocial_identity_link_admins', 'SELECT') AS runtime_can_read_admin_allowlist,
       has_table_privilege('neurosocial_runtime', 'neurosocial_identity_link_audit', 'SELECT') AS runtime_can_read_audit,
       has_table_privilege('neurosocial_identity_admin', 'neurosocial_identity_link_audit', 'INSERT') AS admin_can_audit,
       has_table_privilege('neurosocial_identity_admin', 'neurosocial_identity_link_audit', 'UPDATE') AS admin_can_update_audit,
       has_table_privilege('neurosocial_identity_admin', 'neurosocial_identity_link_audit', 'DELETE') AS admin_can_delete_audit;
   ```
   Expected: runtime can read; runtime INSERT/UPDATE/DELETE are false; admin can insert audit records. Also inspect `pg_auth_members`, table ownership, schema privileges, and sequence privileges; `has_table_privilege` alone does not prove there are no inherited or ownership-based bypasses. Verify the runtime role cannot read the admin allowlist or audit table and cannot modify identity links.
   Run these catalog checks while connected as a DBA. Review every direct and transitive membership returned by the recursive query; neither dedicated login may inherit or be able to SET ROLE into a broad owner or administrator role. The query intentionally lists all reachable memberships, including memberships that may require SET ROLE rather than automatic inheritance. Both roles should be non-superuser, non-createdb, non-createrole, non-replication, and must not have BYPASSRLS:
   ```sql
   SELECT rolname, rolcanlogin, rolinherit, rolsuper, rolcreatedb,
          rolcreaterole, rolreplication, rolbypassrls
   FROM pg_roles
   WHERE rolname IN ('neurosocial_runtime', 'neurosocial_identity_admin');

   WITH RECURSIVE role_memberships AS (
       SELECT member.oid AS login_oid, member.rolname AS login_role,
              granted.oid AS granted_oid, granted.rolname AS granted_role,
              1 AS depth, ARRAY[member.oid, granted.oid] AS role_path
       FROM pg_auth_members AS membership
       JOIN pg_roles AS member ON member.oid = membership.member
       JOIN pg_roles AS granted ON granted.oid = membership.roleid
       WHERE member.rolname IN ('neurosocial_runtime', 'neurosocial_identity_admin')
       UNION ALL
       SELECT chain.login_oid, chain.login_role,
              granted.oid, granted.rolname, chain.depth + 1,
              chain.role_path || granted.oid
       FROM role_memberships AS chain
       JOIN pg_auth_members AS membership ON membership.member = chain.granted_oid
       JOIN pg_roles AS granted ON granted.oid = membership.roleid
       WHERE NOT granted.oid = ANY(chain.role_path)
   )
   SELECT login_role, granted_role, depth
   FROM role_memberships
   ORDER BY login_role, depth, granted_role;

   SELECT namespace.nspname AS schema_name,
          schema_owner.rolname AS schema_owner
   FROM pg_namespace AS namespace
   JOIN pg_roles AS schema_owner ON schema_owner.oid = namespace.nspowner
   WHERE namespace.nspname = current_schema();

   SELECT namespace.nspname AS schema_name, relation.relname AS object_name,
          owner.rolname AS object_owner, relation.relkind
   FROM pg_class AS relation
   JOIN pg_namespace AS namespace ON namespace.oid = relation.relnamespace
   JOIN pg_roles AS owner ON owner.oid = relation.relowner
   WHERE namespace.nspname = current_schema()
     AND relation.relname IN (
       'users', 'neurosocial_identity_links',
       'neurosocial_identity_link_admins', 'neurosocial_identity_link_audit',
       'neurosocial_identity_link_audit_audit_id_seq'
     );

   SELECT
       has_schema_privilege('neurosocial_runtime', current_schema(), 'USAGE') AS runtime_schema_usage,
       has_schema_privilege('neurosocial_runtime', current_schema(), 'CREATE') AS runtime_schema_create,
       has_schema_privilege('neurosocial_identity_admin', current_schema(), 'CREATE') AS admin_schema_create,
       has_sequence_privilege('neurosocial_identity_admin',
           'neurosocial_identity_link_audit_audit_id_seq', 'USAGE') AS admin_audit_sequence_usage;
   ```
   Example hardening statements (replace the schema and owner with the independently verified staging values, and run as the DBA):
   ```sql
   ALTER DEFAULT PRIVILEGES FOR ROLE neurosocial_migration_owner
       REVOKE EXECUTE ON FUNCTIONS FROM PUBLIC;
   ALTER DEFAULT PRIVILEGES FOR ROLE neurosocial_migration_owner
       IN SCHEMA neurosocial
       REVOKE ALL ON TABLES FROM PUBLIC;
   ALTER DEFAULT PRIVILEGES FOR ROLE neurosocial_migration_owner
       IN SCHEMA neurosocial
       REVOKE ALL ON SEQUENCES FROM PUBLIC;
   ALTER DEFAULT PRIVILEGES FOR ROLE neurosocial_migration_owner
       IN SCHEMA neurosocial
       REVOKE EXECUTE ON FUNCTIONS FROM PUBLIC;
   ```
   These statements are a starting point, not a substitute for reviewing all global and schema-specific defaults and all future object types used by the application.
   Before running the gate, the DBA must inspect `pg_default_acl` for both global and target-schema defaults for the migration owner. Explicitly revoke default privileges that would expose future tables, sequences, or functions to PUBLIC/runtime/admin roles. In particular, revoke default function EXECUTE from PUBLIC for the migration owner, and review global defaults separately because schema-specific defaults do not cancel global grants. The machine gate below rejects explicit global or target-schema default ACL grants to PUBLIC or either application role for objects created by the dedicated migration owner; it does not replace review of implicit PostgreSQL defaults or other roles that may create objects.
   Expected: roles can log in but have no elevated attributes; no membership grants broad privileges; protected tables and target schema are owned only by a non-login, non-privileged dedicated migration owner; runtime and admin have schema USAGE but neither has schema CREATE; admin has audit sequence USAGE only as required. Review default privileges and inherited grants as well. Adapt current_schema() to the explicitly verified target schema if the session search path contains more than one schema.
   For a machine-enforced gate, run the following assertion block after replacing the role names, schema and migration-owner name with the approved staging values. It raises an exception on the first failed condition; a successful completion means only that these listed checks passed, not that the provider or application is production-ready:
   ```sql
   DO $gate$
   DECLARE
       target_schema text := current_schema();
       expected_owner text := 'neurosocial_migration_owner';
       role_row record;
       object_row record;
   BEGIN
       IF target_schema IS NULL THEN
           RAISE EXCEPTION 'No target schema is selected; set and verify search_path first';
       END IF;

       FOR role_row IN
           SELECT * FROM pg_roles
           WHERE rolname IN ('neurosocial_runtime', 'neurosocial_identity_admin')
       LOOP
           IF NOT role_row.rolcanlogin
              OR role_row.rolsuper OR role_row.rolcreatedb
              OR role_row.rolcreaterole OR role_row.rolreplication
              OR role_row.rolbypassrls THEN
               RAISE EXCEPTION 'Unsafe attributes on role %', role_row.rolname;
           END IF;
       END LOOP;

       IF (SELECT count(*) FROM pg_roles
           WHERE rolname IN ('neurosocial_runtime', 'neurosocial_identity_admin')) <> 2 THEN
           RAISE EXCEPTION 'Both dedicated login roles must exist';
       END IF;

       IF NOT EXISTS (
           SELECT 1
           FROM pg_roles owner_role
           WHERE owner_role.rolname = expected_owner
             AND NOT owner_role.rolcanlogin
             AND NOT owner_role.rolsuper
             AND NOT owner_role.rolcreatedb
             AND NOT owner_role.rolcreaterole
             AND NOT owner_role.rolreplication
             AND NOT owner_role.rolbypassrls
       ) THEN
           RAISE EXCEPTION 'Migration owner must be a non-login, non-privileged role with no role memberships';
       END IF;

       IF EXISTS (
           SELECT 1 FROM pg_auth_members membership
           JOIN pg_roles member ON member.oid = membership.member
           WHERE member.rolname IN ('neurosocial_runtime', 'neurosocial_identity_admin')
       ) THEN
           RAISE EXCEPTION 'Dedicated login roles must not inherit or SET ROLE into other roles';
       END IF;

       IF EXISTS (
           SELECT 1
           FROM pg_auth_members membership
           JOIN pg_roles migration_owner ON migration_owner.oid = membership.roleid
           JOIN pg_roles granted_member ON granted_member.oid = membership.member
           WHERE migration_owner.rolname = expected_owner
       ) OR EXISTS (
           SELECT 1
           FROM pg_auth_members membership
           JOIN pg_roles migration_owner ON migration_owner.oid = membership.member
           WHERE migration_owner.rolname = expected_owner
       ) THEN
           RAISE EXCEPTION 'Migration owner must not inherit or grant membership in other roles';
       END IF;

       IF NOT has_schema_privilege('neurosocial_runtime', target_schema, 'USAGE')
          OR NOT has_schema_privilege('neurosocial_identity_admin', target_schema, 'USAGE')
          OR has_schema_privilege('neurosocial_runtime', target_schema, 'CREATE')
          OR has_schema_privilege('neurosocial_identity_admin', target_schema, 'CREATE') THEN
           RAISE EXCEPTION 'Unexpected schema privileges';
       END IF;

       IF NOT has_column_privilege('neurosocial_runtime', target_schema || '.neurosocial_identity_links', 'identity_provider', 'SELECT')
          OR NOT has_column_privilege('neurosocial_runtime', target_schema || '.neurosocial_identity_links', 'external_subject', 'SELECT')
          OR NOT has_column_privilege('neurosocial_runtime', target_schema || '.neurosocial_identity_links', 'user_id', 'SELECT')
          OR NOT has_column_privilege('neurosocial_runtime', target_schema || '.neurosocial_identity_links', 'status', 'SELECT')
          OR has_table_privilege('neurosocial_runtime', target_schema || '.neurosocial_identity_links', 'SELECT')
          OR has_table_privilege('neurosocial_runtime', target_schema || '.neurosocial_identity_links', 'INSERT')
          OR has_table_privilege('neurosocial_runtime', target_schema || '.neurosocial_identity_links', 'UPDATE')
          OR has_table_privilege('neurosocial_runtime', target_schema || '.neurosocial_identity_links', 'DELETE')
          OR has_table_privilege('neurosocial_runtime', target_schema || '.neurosocial_identity_links', 'TRUNCATE')
          OR has_table_privilege('neurosocial_runtime', target_schema || '.neurosocial_identity_links', 'REFERENCES')
          OR has_table_privilege('neurosocial_runtime', target_schema || '.neurosocial_identity_links', 'TRIGGER')
          OR has_column_privilege('neurosocial_runtime', target_schema || '.neurosocial_identity_links', 'identity_provider', 'INSERT')
          OR has_column_privilege('neurosocial_runtime', target_schema || '.neurosocial_identity_links', 'external_subject', 'INSERT')
          OR has_column_privilege('neurosocial_runtime', target_schema || '.neurosocial_identity_links', 'user_id', 'INSERT')
          OR has_column_privilege('neurosocial_runtime', target_schema || '.neurosocial_identity_links', 'status', 'INSERT')
          OR has_column_privilege('neurosocial_runtime', target_schema || '.neurosocial_identity_links', 'revoked_at', 'INSERT')
          OR has_column_privilege('neurosocial_runtime', target_schema || '.neurosocial_identity_links', 'identity_provider', 'UPDATE')
          OR has_column_privilege('neurosocial_runtime', target_schema || '.neurosocial_identity_links', 'external_subject', 'UPDATE')
          OR has_column_privilege('neurosocial_runtime', target_schema || '.neurosocial_identity_links', 'user_id', 'UPDATE')
          OR has_column_privilege('neurosocial_runtime', target_schema || '.neurosocial_identity_links', 'status', 'UPDATE')
          OR has_column_privilege('neurosocial_runtime', target_schema || '.neurosocial_identity_links', 'revoked_at', 'UPDATE')
          OR has_table_privilege('neurosocial_runtime', target_schema || '.neurosocial_identity_link_admins', 'SELECT')
          OR has_table_privilege('neurosocial_runtime', target_schema || '.neurosocial_identity_link_audit', 'SELECT') THEN
           RAISE EXCEPTION 'Runtime identity-link privileges do not match least-privilege policy';
       END IF;

       IF has_table_privilege('neurosocial_identity_admin', target_schema || '.neurosocial_identity_links', 'DELETE')
          OR has_table_privilege('neurosocial_identity_admin', target_schema || '.neurosocial_identity_links', 'TRUNCATE')
          OR has_table_privilege('neurosocial_identity_admin', target_schema || '.neurosocial_identity_links', 'REFERENCES')
          OR has_table_privilege('neurosocial_identity_admin', target_schema || '.neurosocial_identity_links', 'TRIGGER')
          OR has_table_privilege('neurosocial_identity_admin', target_schema || '.neurosocial_identity_links', 'INSERT')
          OR has_table_privilege('neurosocial_identity_admin', target_schema || '.neurosocial_identity_links', 'UPDATE') THEN
           RAISE EXCEPTION 'Admin identity-link table privileges are broader than approved column grants';
       END IF;

       IF NOT has_table_privilege('neurosocial_identity_admin', target_schema || '.neurosocial_identity_link_admins', 'SELECT')
          OR has_table_privilege('neurosocial_identity_admin', target_schema || '.users', 'SELECT')
          OR has_table_privilege('neurosocial_identity_admin', target_schema || '.neurosocial_identity_links', 'SELECT')
          OR has_table_privilege('neurosocial_identity_admin', target_schema || '.neurosocial_identity_link_audit', 'SELECT')
          OR NOT has_column_privilege('neurosocial_identity_admin', target_schema || '.users', 'id', 'SELECT')
          OR NOT has_column_privilege('neurosocial_identity_admin', target_schema || '.users', 'active', 'SELECT')
          OR NOT has_column_privilege('neurosocial_identity_admin', target_schema || '.neurosocial_identity_links', 'identity_provider', 'SELECT')
          OR NOT has_column_privilege('neurosocial_identity_admin', target_schema || '.neurosocial_identity_links', 'external_subject', 'SELECT')
          OR NOT has_column_privilege('neurosocial_identity_admin', target_schema || '.neurosocial_identity_links', 'user_id', 'SELECT')
          OR NOT has_column_privilege('neurosocial_identity_admin', target_schema || '.neurosocial_identity_links', 'status', 'SELECT')
          OR has_table_privilege('neurosocial_identity_admin', target_schema || '.neurosocial_identity_link_admins', 'INSERT')
          OR has_table_privilege('neurosocial_identity_admin', target_schema || '.neurosocial_identity_link_admins', 'UPDATE')
          OR has_table_privilege('neurosocial_identity_admin', target_schema || '.neurosocial_identity_link_admins', 'DELETE')
          OR NOT has_column_privilege('neurosocial_identity_admin', target_schema || '.neurosocial_identity_links', 'identity_provider', 'INSERT')
          OR NOT has_column_privilege('neurosocial_identity_admin', target_schema || '.neurosocial_identity_links', 'external_subject', 'INSERT')
          OR NOT has_column_privilege('neurosocial_identity_admin', target_schema || '.neurosocial_identity_links', 'user_id', 'INSERT')
          OR has_column_privilege('neurosocial_identity_admin', target_schema || '.neurosocial_identity_links', 'status', 'INSERT')
          OR has_column_privilege('neurosocial_identity_admin', target_schema || '.neurosocial_identity_links', 'revoked_at', 'INSERT')
          OR NOT has_column_privilege('neurosocial_identity_admin', target_schema || '.neurosocial_identity_links', 'status', 'UPDATE')
          OR NOT has_column_privilege('neurosocial_identity_admin', target_schema || '.neurosocial_identity_links', 'revoked_at', 'UPDATE')
          OR has_column_privilege('neurosocial_identity_admin', target_schema || '.neurosocial_identity_links', 'identity_provider', 'UPDATE')
          OR has_column_privilege('neurosocial_identity_admin', target_schema || '.neurosocial_identity_links', 'external_subject', 'UPDATE')
          OR has_column_privilege('neurosocial_identity_admin', target_schema || '.neurosocial_identity_links', 'user_id', 'UPDATE') THEN
           RAISE EXCEPTION 'Admin identity-link privileges do not match the restricted column policy';
       END IF;

       IF NOT has_table_privilege('neurosocial_identity_admin', target_schema || '.neurosocial_identity_link_audit', 'INSERT')
          OR has_table_privilege('neurosocial_identity_admin', target_schema || '.neurosocial_identity_link_audit', 'SELECT')
          OR has_table_privilege('neurosocial_identity_admin', target_schema || '.neurosocial_identity_link_audit', 'UPDATE')
          OR has_table_privilege('neurosocial_identity_admin', target_schema || '.neurosocial_identity_link_audit', 'DELETE')
          OR has_table_privilege('neurosocial_identity_admin', target_schema || '.neurosocial_identity_link_audit', 'TRUNCATE')
          OR has_table_privilege('neurosocial_identity_admin', target_schema || '.neurosocial_identity_link_audit', 'REFERENCES')
          OR has_table_privilege('neurosocial_identity_admin', target_schema || '.neurosocial_identity_link_audit', 'TRIGGER')
          OR NOT has_sequence_privilege('neurosocial_identity_admin',
              target_schema || '.neurosocial_identity_link_audit_audit_id_seq', 'USAGE') THEN
           RAISE EXCEPTION 'Admin audit privileges do not match insert-only policy';
       END IF;

       IF EXISTS (
           SELECT 1
           FROM pg_namespace target_namespace
           CROSS JOIN LATERAL aclexplode(
               COALESCE(
                   target_namespace.nspacl,
                   acldefault('n', target_namespace.nspowner)
               )
           ) schema_acl
           WHERE target_namespace.nspname = target_schema
             AND schema_acl.grantee = 0
             AND schema_acl.privilege_type = 'CREATE'
       ) THEN
           RAISE EXCEPTION 'PUBLIC must not have CREATE privilege on the target schema';
       END IF;

       IF EXISTS (
           SELECT 1
           FROM pg_default_acl default_acl
           JOIN pg_roles default_owner
             ON default_owner.oid = default_acl.defaclrole
           LEFT JOIN pg_namespace default_schema
             ON default_schema.oid = default_acl.defaclnamespace
           CROSS JOIN LATERAL aclexplode(default_acl.defaclacl) default_privilege
           WHERE default_owner.rolname = expected_owner
             AND (
                 default_acl.defaclnamespace = 0
                 OR default_schema.nspname = target_schema
             )
             AND default_privilege.grantee IN (
                 0,
                 (SELECT oid FROM pg_roles WHERE rolname = 'neurosocial_runtime'),
                 (SELECT oid FROM pg_roles WHERE rolname = 'neurosocial_identity_admin')
             )
       ) THEN
           RAISE EXCEPTION 'Global or target-schema default privileges must not grant access to PUBLIC or application roles';
       END IF;

       IF EXISTS (
           SELECT 1
           FROM pg_proc protected_function
           JOIN pg_namespace function_schema
             ON function_schema.oid = protected_function.pronamespace
           CROSS JOIN LATERAL aclexplode(
               COALESCE(
                   protected_function.proacl,
                   acldefault('f', protected_function.proowner)
               )
           ) function_acl
           WHERE function_schema.nspname = target_schema
             AND protected_function.proname = 'neurosocial_reject_identity_audit_mutation'
             AND function_acl.privilege_type = 'EXECUTE'
             AND function_acl.grantee IN (
                 0,
                 (SELECT oid FROM pg_roles WHERE rolname = 'neurosocial_runtime'),
                 (SELECT oid FROM pg_roles WHERE rolname = 'neurosocial_identity_admin')
             )
       ) THEN
           RAISE EXCEPTION 'Audit trigger function execution must not be granted to PUBLIC or application roles';
       END IF;

       IF NOT EXISTS (
           SELECT 1
           FROM pg_trigger trigger_row
           JOIN pg_proc trigger_function ON trigger_function.oid = trigger_row.tgfoid
           JOIN pg_namespace trigger_function_schema
             ON trigger_function_schema.oid = trigger_function.pronamespace
           WHERE trigger_row.tgrelid = to_regclass(
               format('%I.%I', target_schema, 'neurosocial_identity_link_audit')
           )
             AND trigger_row.tgname = 'trg_neurosocial_identity_audit_immutable'
             AND NOT trigger_row.tgisinternal
             AND trigger_row.tgenabled IN ('O', 'A', 'B')
             AND (trigger_row.tgtype & 24) = 24
             AND (trigger_row.tgtype & 2) = 2
             AND (trigger_row.tgtype & 1) = 1
             AND trigger_function_schema.nspname = target_schema
             AND trigger_function.proname = 'neurosocial_reject_identity_audit_mutation'
             AND trigger_function.prorettype = 'trigger'::regtype
       ) THEN
           RAISE EXCEPTION 'Append-only audit trigger is missing, disabled, or misconfigured';
       END IF;

       IF (SELECT owner.rolname
           FROM pg_namespace namespace
           JOIN pg_roles owner ON owner.oid = namespace.nspowner
           WHERE namespace.nspname = target_schema) IS DISTINCT FROM expected_owner THEN
           RAISE EXCEPTION 'Target schema must be owned by %', expected_owner;
       END IF;

       IF (SELECT count(*) FROM pg_class relation
           JOIN pg_namespace namespace ON namespace.oid = relation.relnamespace
           WHERE namespace.nspname = target_schema
             AND relation.relname IN (
                 'users', 'neurosocial_identity_links',
                 'neurosocial_identity_link_admins', 'neurosocial_identity_link_audit',
                 'neurosocial_identity_link_audit_audit_id_seq'
             )) <> 5 THEN
           RAISE EXCEPTION 'One or more expected tables/sequences are missing';
       END IF;

       FOR object_row IN
           SELECT relation.relname, owner.rolname AS owner_name
           FROM pg_class relation
           JOIN pg_namespace namespace ON namespace.oid = relation.relnamespace
           JOIN pg_roles owner ON owner.oid = relation.relowner
           WHERE namespace.nspname = target_schema
             AND relation.relname IN (
                 'users', 'neurosocial_identity_links',
                 'neurosocial_identity_link_admins', 'neurosocial_identity_link_audit',
                 'neurosocial_identity_link_audit_audit_id_seq'
             )
       LOOP
           IF object_row.owner_name <> expected_owner THEN
               RAISE EXCEPTION 'Object % has unexpected owner %',
                   object_row.relname, object_row.owner_name;
           END IF;
       END LOOP;
   END $gate$;
   ```
   This strict profile expects no role memberships at all and a dedicated migration owner for the listed objects. If the approved provider design needs a different arrangement, revise the policy and tests before running this gate; do not weaken it ad hoc during deployment.

14. Run the provider-specific backup and restore rehearsal before any application integration is considered.

The audit trigger protects against ordinary UPDATE/DELETE operations; a table owner or superuser can still bypass or disable it. The machine gate verifies that the expected trigger exists and is enabled, but does not make the audit log cryptographically tamper-proof.\n\nThe migration scripts deliberately do not create or alter the parent `users` table. Migration 001 checks its required columns/types before creating friend graph tables. Migration 002 requires `users`, `friendships`, and `friend_blocks` to exist first. Migrations 003 and 007 extend and harden the game schema; migrations 004 and 005 add explicit external identity-link metadata, a database-role allowlist, and an audit log. None of these migrations provisions or copies user accounts.

## Backup and restore rehearsal

Before any app integration, follow [the isolated backup and restore rehearsal](NEUROSOCIAL_POSTGRESQL_BACKUP_RESTORE_REHEARSAL.md). It requires approved RPO/RTO targets, a separate synthetic-data restore target, security/ownership validation, and reviewer sign-off. No hosted backup or restore has been performed yet.

## Manual execution template

Use a trusted administrator workstation or provider console, with credentials injected securely by the approved secret manager. Do not paste credentials into shell history or CI logs.

Example command shape only (replace the file paths as appropriate; never put a literal credential in this document):

```sh
psql "$NEUROLENS_STAGING_DATABASE_URL" --set ON_ERROR_STOP=1 --single-transaction --file migrations/postgresql/001_neurosocial_friend_graph.sql
psql "$NEUROLENS_STAGING_DATABASE_URL" --set ON_ERROR_STOP=1 --single-transaction --file migrations/postgresql/002_neurosocial_friend_games.sql
psql "$NEUROLENS_STAGING_DATABASE_URL" --set ON_ERROR_STOP=1 --single-transaction --file migrations/postgresql/003_neurosocial_blocked_game_cancellation.sql
psql "$NEUROLENS_STAGING_DATABASE_URL" --set ON_ERROR_STOP=1 --single-transaction --file migrations/postgresql/004_neurosocial_identity_links.sql
psql "$NEUROLENS_STAGING_DATABASE_URL" --set ON_ERROR_STOP=1 --single-transaction --file migrations/postgresql/005_neurosocial_identity_link_admin.sql
psql "$NEUROLENS_STAGING_DATABASE_URL" --set ON_ERROR_STOP=1 --single-transaction --file migrations/postgresql/006_neurosocial_friend_mutes.sql
```

The example assumes `psql` receives the URL from a secure environment injection. Do not run until the target has been independently verified as disposable staging. If either migration fails, stop and inspect the database state; do not blindly retry or run against another environment.

## Account deactivation and deletion behavior

- Deactivation: the identity resolver joins the mapped account to
  `users` and requires `active IS TRUE`. A deactivated PostgreSQL account
  therefore fails closed for NeuroSocial identity resolution without needing
  to delete its mapping. Reactivation, if approved by the account policy, does
  not itself create or change an identity link.
- Deletion: `neurosocial_identity_links.user_id` references `users(id)`
  with `ON DELETE CASCADE`. Deleting a PostgreSQL account removes its live
  identity mapping. The current identity audit table deliberately has no
  foreign key to `users`, so the historical audit row remains.
- Privacy implication: the retained audit row contains the legacy subject,
  PostgreSQL user ID, actor database role, approval reference, and verification
  method. This is not anonymous data. Before hosted rollout, the data
  controller must approve a documented retention period, access restrictions,
  deletion/erasure handling, and any legally required pseudonymization. Do not
  promise complete erasure while these audit identifiers are retained.
- Do not manually delete identity-link or audit rows to satisfy a user request.
  Follow the approved retention and privacy process; preserve evidence only
  where a valid policy or legal basis requires it.

## NeuroSocial social-data deletion and moderation retention

The current foreign-key policy cascades account deletion through friend-request
preferences, friend requests, request events, reports, friendships, blocks, and
friend game sessions. A game session involving a deleted participant is removed;
it cannot subsequently be listed or opened through the participant repository.
Deactivated accounts are different: their rows remain, but game-session
operations require both participants to remain active and access is denied
while either participant is inactive.

Important moderation limitation: `friend_reports` currently references both
reporter and reported accounts with `ON DELETE CASCADE`. Deleting either
account therefore deletes the report record. This schema does not provide
moderation-case retention after account deletion. Before public launch, the
data controller and moderation owner must decide whether a narrowly scoped,
pseudonymized report record must be retained for a defined period. Any change
must specify purpose, lawful basis, access controls, retention/deletion dates,
and a process for data-subject requests; it must not silently retain report
details indefinitely. Until that policy and a reviewed migration exist, do not
claim that deleted-account reports remain available to moderators.

## Revoked identity links and account recovery

Revocation is terminal for the existing legacy subject in the current schema. The
identity-link primary key retains the historical row, including its revoked
status and timestamp; the unique provider/account constraint also prevents
silently assigning the same PostgreSQL account to another legacy subject.
Consequently, the normal provisioning function cannot reactivate or overwrite a
revoked mapping.

If a person disputes a revocation or needs account recovery:

1. Keep the existing mapping revoked while the case is reviewed. Do not delete
   the row, edit its status manually, or bypass the unique constraints.
2. Verify account ownership and current consent through the approved human
   support process using independent evidence. A previous approval reference
   is not sufficient by itself.
3. Require a separately reviewed recovery decision and a new auditable
   administrative workflow before changing the schema or mapping. That future
   workflow must preserve the original link/revocation history, record the
   recovery approvers and evidence reference, prevent concurrent competing
   mappings, and emit an append-only audit event in the same transaction.
4. Until such a workflow is designed, reviewed, migrated, and tested, do not
   relink the same legacy subject. Escalate the case for manual resolution
   outside the application.

This is an intentional fail-closed limitation, not a completed self-service
account recovery feature. Never tell a user that recovery or relinking is
available merely because the admin provisioning function exists.

## Required post-migration verification

- Confirm the current database/provider project is the approved staging target.
- Confirm the expected tables and indexes exist in the intended schema.
- Inspect constraints and foreign keys; verify they reference the staging `users(id)` table.
- Verify runtime and administrator are separate login roles, neither owns protected tables, and neither inherits broad owner privileges.
- Verify effective runtime privileges are read-only on identity links and deny access to the admin allowlist and audit table.
- Verify administrator grants are limited to the columns/tables above, including audit-sequence USAGE; verify no audit UPDATE/DELETE.
- Verify no production records were copied or modified.
- Exercise rollback using synthetic test records inside a disposable test transaction/database.
- Run concurrency tests for duplicate pending requests and game submissions.
- Run cross-account access tests for challenge payloads, scores, blocks, and revoked friendships.
- Complete backup/restore and restart-persistence tests.
- Record migration version/checksum and reviewer approval without recording secrets or personal data.

## Not yet implemented

- No approved hosted PostgreSQL connection, provider credentials, migration runner, or migration tracking table. Isolated PostgreSQL repositories, the service facade, and the new admin workflow exist on the staging branch, but are not wired to the app and do not prove hosted readiness.
- No provider selection, credentials, hosted schema execution, migration runner, or migration tracking table.
- No row-level security policy or production data migration.
- A read-only identity resolver and service facade now exist and have unit/integration coverage. The facade resolves a fresh active identity link before each friend/game repository operation and fails closed when no active mapping exists. The facade and PostgreSQL repositories are not wired into the Streamlit UI; the existing NeuroSocial page still uses SQLite.
- A restricted server-side identity-link provisioning/revocation module and migration 005 now exist on the staging branch. They require a DBA-allowlisted dedicated database login role, an active target account, and approval/verification references; link changes and revocations are audited transactionally. The module requires a non-autocommit connection and leaves commit/rollback to its caller; the caller must commit only after the complete operation succeeds and roll back on every error. It does not create an internal transaction boundary or commit automatically. The module is not wired to an admin UI or app entry point. No database role has been allowlisted and no link has been provisioned in a real staging database. Human ownership/consent verification remains a prerequisite and is not performed by this code.
- No app entry-point wiring; `modules/neurosocial_page.py` remains unwired and still uses the SQLite friend/game service functions.
- No hosted staging two-account test, concurrency test, or backup/restore proof.

The PostgreSQL adapter must be implemented separately from the SQLite store. Do not mechanically translate SQLite SQL or replace a SQLite connection with a PostgreSQL connection string. Preserve transaction boundaries, locking, account authorization, and fail-closed behavior with PostgreSQL-specific queries and tests.


## Restricted report moderation role (migrations 008–009)

Report moderation is a separate privileged workflow. It is not part of the ordinary application/runtime role and is not exposed in the current app UI.

After migrations 008 and 009, a DBA must create a dedicated, non-owner, non-superuser login role (example: neurosocial_report_moderator) and explicitly add that login to neurosocial_report_moderators. Do not reuse the runtime role, identity-link administrator role, migration owner, or a role with inherited broad privileges. The function owner must be a trusted non-login migration owner, not a superuser or application role.

Grant the moderator only schema USAGE and EXECUTE on the two reviewed functions. Explicitly remove direct table/sequence privileges, including any inherited or earlier grants:

~~~sql
REVOKE ALL ON neurosocial_report_moderators FROM neurosocial_report_moderator;
REVOKE ALL ON friend_reports FROM neurosocial_report_moderator;
REVOKE ALL ON neurosocial_report_moderation_audit FROM neurosocial_report_moderator;
REVOKE ALL ON SEQUENCE neurosocial_report_moderation_audit_audit_id_seq
    FROM neurosocial_report_moderator;
GRANT USAGE ON SCHEMA neurosocial TO neurosocial_report_moderator;
GRANT EXECUTE ON FUNCTION neurosocial_list_pending_reports(integer)
    TO neurosocial_report_moderator;
GRANT EXECUTE ON FUNCTION neurosocial_review_report(text, text, text)
    TO neurosocial_report_moderator;
~~~

Replace neurosocial with the verified target schema. Schema-qualify functions if the DBA session search_path is not pinned. The function owner needs SELECT on the moderator allowlist and report queue, SELECT/UPDATE on report rows, INSERT on the audit table, and USAGE on the audit identity sequence. Grant those privileges to the trusted function owner only; do not grant them to the moderator login.

Migration 009 creates SECURITY DEFINER functions with a pinned search_path, schema-qualified table references, active allowlist checks against session_user, queue bounds, and an atomic review plus audit insert. It revokes PUBLIC EXECUTE. The moderator receives no direct UPDATE, INSERT, DELETE, or TRUNCATE rights on protected tables. Verify effective privileges, role memberships, schema/object ownership, function ownership, and that the function owner is not a superuser/BYPASSRLS role. A table owner or superuser can still alter the schema or functions; this is not a cryptographically tamper-proof audit system.

The Python service calls only neurosocial_list_pending_reports and neurosocial_review_report; it does not read the allowlist or perform direct table DML. The caller owns the transaction: commit after successful return and roll back on any exception. If audit insertion fails, the status change and audit insertion are part of the same database statement and transaction and must roll back together. Allowed outcomes are reviewed, dismissed, and actioned; each requires a rationale of 1–500 characters.

Migrations 008–009 create schema and functions only. They do not create login roles, allowlist a moderator, apply provider grants, create a moderation dashboard, or wire moderation into the app. No hosted migration or moderation role has been provisioned.
