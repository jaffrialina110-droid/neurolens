# NeuroSocial PostgreSQL staging migrations

**Status: isolated code and CI integration tests only.** GitHub Actions uses a disposable PostgreSQL service to exercise migrations and synthetic-account tests. No hosted PostgreSQL provider has been selected or connected, and no persistent staging database has been migrated. Do not describe NeuroSocial as hosted-ready or app-integrated.

## Safety boundary

- Use only a newly provisioned, dedicated, disposable staging database.
- Never point these migrations at production, the current live app database, or a
  database containing real user records.
- Do not copy production users, journal entries, private journey/vault content,
  credentials, or secrets into staging.
- Keep the connection URL in the host's secret manager. Never commit it, print it,
  place it in browser/client state, or include it in logs.
- A database name containing the word `staging` is not proof of isolation.
  Verify provider project ID, host, database, owner, network policy, and backup
  target independently before running anything.
- Run only after a reviewer confirms the exact target and the expected schema.

## Migration order

1. Provision an empty staging database and establish its approved parent
   `users` table through a separately reviewed staging-only setup.
2. Verify the parent table has:
   - `id`: text/varchar primary key
   - `active`: boolean
   - `username`: text/varchar
   - `display_name`: text/varchar
3. Run `001_neurosocial_friend_graph.sql`.
4. Review the created friend graph tables and indexes.
5. Run `002_neurosocial_friend_games.sql`.
6. Run `003_neurosocial_blocked_game_cancellation.sql` and verify cancelled-game status constraints and indexes.
7. Run `004_neurosocial_identity_links.sql` and verify explicit identity-link uniqueness and revocation constraints.
8. Run `005_neurosocial_identity_link_admin.sql` and verify the database-role allowlist, append-only audit trigger, and restricted table privileges.
9. Before provisioning any mapping, a DBA must create/enable a dedicated database login role for the approved identity administrator and explicitly insert that role into `neurosocial_identity_link_admins`. Do not allowlist the ordinary application/web role.
10. Grant only the minimum column/table permissions needed by the admin module. Example role name below is a placeholder:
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
   ```
   The DBA—not the admin module—must manage the allowlist. Do not grant the admin role DDL, user-table write, audit UPDATE/DELETE, or broad access to private user data.
11. Run the provider-specific backup and restore rehearsal before any application integration is considered.

The migration scripts deliberately do not create or alter the parent `users`
table. Migration 001 checks its required columns/types before creating friend
graph tables. Migration 002 requires `users`, `friendships`, and
`friend_blocks` to exist first. Migrations 003 and 004 extend the existing game schema and add explicit external identity-link metadata; migration 005 adds a database-role allowlist and audit log. None of these migrations provisions or copies user accounts.

## Manual execution template

Use a trusted administrator workstation or provider console, with credentials
injected securely by the approved secret manager. Do not paste credentials into
shell history or CI logs.

Example command shape only (replace the file paths as appropriate; never put a
literal credential in this document):

```sh
psql "$NEUROLENS_STAGING_DATABASE_URL" \
  --set ON_ERROR_STOP=1 \
  --single-transaction \
  --file migrations/postgresql/001_neurosocial_friend_graph.sql

psql "$NEUROLENS_STAGING_DATABASE_URL" \
  --set ON_ERROR_STOP=1 \
  --single-transaction \
  --file migrations/postgresql/002_neurosocial_friend_games.sql

psql "$NEUROLENS_STAGING_DATABASE_URL" \
  --set ON_ERROR_STOP=1 \
  --single-transaction \
  --file migrations/postgresql/003_neurosocial_blocked_game_cancellation.sql

psql "$NEUROLENS_STAGING_DATABASE_URL" \
  --set ON_ERROR_STOP=1 \
  --single-transaction \
  --file migrations/postgresql/004_neurosocial_identity_links.sql

psql "$NEUROLENS_STAGING_DATABASE_URL" \
  --set ON_ERROR_STOP=1 \
  --single-transaction \
  --file migrations/postgresql/005_neurosocial_identity_link_admin.sql
```

The example assumes `psql` receives the URL from a secure environment injection.
Do not run until the target has been independently verified as disposable
staging. If either migration fails, stop and inspect the database state; do not
blindly retry or run against another environment.

## Required post-migration verification

- Confirm the current database/provider project is the approved staging target.
- Confirm the expected tables and indexes exist in the intended schema.
- Inspect constraints and foreign keys; verify they reference the staging
  `users(id)` table.
- Verify no production records were copied or modified.
- Exercise rollback using synthetic test records inside a disposable test
  transaction/database.
- Run concurrency tests for duplicate pending requests and game submissions.
- Run cross-account access tests for challenge payloads, scores, blocks, and
  revoked friendships.
- Complete backup/restore and restart-persistence tests.
- Record migration version/checksum and reviewer approval without recording
  secrets or personal data.

## Not yet implemented

- No approved hosted PostgreSQL connection, provider credentials, migration runner, or migration tracking table. Isolated PostgreSQL repositories, the service facade, and the new admin workflow exist on the staging branch, but are not wired to the app and do not prove hosted readiness.
- No provider selection, credentials, hosted schema execution, migration runner, or
  migration tracking table.
- No row-level security policy or production data migration.
- A read-only identity resolver and service-facade method now exist and have unit/integration coverage. They fail closed when no active mapping exists. They are not yet wired into every repository operation or the Streamlit UI.
- A restricted server-side identity-link provisioning/revocation module and migration 005 now exist on the staging branch. They require a DBA-allowlisted dedicated database login role, an active target account, and approval/verification references; link changes and revocations are audited transactionally. The module is not wired to an admin UI or app entry point. No database role has been allowlisted and no link has been provisioned in a real staging database. Human ownership/consent verification remains a prerequisite and is not performed by this code.
- No app entry-point wiring; `modules/neurosocial_page.py` remains unwired and still uses the SQLite friend/game service functions.
- No hosted staging two-account test, concurrency test, or backup/restore proof.

The PostgreSQL adapter must be implemented separately from the SQLite store.
Do not mechanically translate SQLite SQL or replace a SQLite connection with a
PostgreSQL connection string. Preserve transaction boundaries, locking,
account authorization, and fail-closed behavior with PostgreSQL-specific
queries and tests.
