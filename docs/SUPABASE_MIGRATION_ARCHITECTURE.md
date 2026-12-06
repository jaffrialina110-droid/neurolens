# NeuroLens external database migration architecture

**Status:** design only — no Supabase project connected, no credentials added, no schema deployed, and no user data migrated.
**Branch:** `neurolens-staging-preview`
**Purpose:** define a safe route from the active legacy SQLite application to a separately managed PostgreSQL database while preserving account identity, encrypted Private Vault data, and existing application behavior.

## 1. Executive decision

Use Supabase Postgres as a candidate managed database, but do not switch the application to it yet. The active legacy app currently uses local SQLite for account and user data. Supabase client initialization in the app is not evidence that these records are already stored in Supabase.

The first implementation should be a **staging-only, additive integration**:
- Separate Supabase staging project; never reuse production credentials or production data.
- Versioned SQL migrations committed to this repository.
- Preserve each legacy text user ID in a mapping table; never coerce it to the separate Phase 1 integer ID.
- Supabase Auth identity is the authentication principal; application tables reference the Auth UUID.
- Enable Row Level Security (RLS), least-privilege grants, and positive/negative policy tests for every exposed table.
- Keep the existing SQLite path available for rollback until staged parity, backup/restore, and acceptance checks pass.
- Do not migrate the Private Vault until encryption/key handling has a dedicated end-to-end test.

## 2. Confirmed source-level data inventory

The following active legacy SQLite tables are created or used in `app.py`:

| Domain | Tables | Migration notes |
|---|---|---|
| Account and preferences | `users`, `user_settings` | Legacy user IDs are random 32-character text IDs. User row includes custom password hash/salt, active flag, role, and session generation. |
| Ayna AI | `ai_conversations`, `ai_messages` | User-owned conversation history. Review insert/query consistency and ownership predicates before moving. |
| Cognitive tasks | `challenge_results` | User-owned results; details may contain personal data. |
| Private Journal | `journal_entries` | `encrypted_content` is Fernet ciphertext; preserve ciphertext byte-for-byte during initial data copy. |
| Private Vault | `journal_vault`, `private_vault_lockouts` | Contains PIN/recovery verifier material and wrapped master-key material. Highly sensitive; do not expose through ordinary profile queries. |
| Research | `research_bookmarks` | User-owned saved article metadata. |
| Consultation | `appointment_requests` | Contains contact/purpose/message/payment/appointment metadata. A second initializer declares a different integer-ID schema; reconcile before migration. |
| Security/audit | `audit_logs`, `login_rate_limits` | Keep rate-limit state server-side and atomic. Do not migrate raw login identifiers; current table stores identifier digests. |
| Staff/operations | `staff_members`, `staff_tasks`, `research_projects` | New staging-created schemas use TEXT account references; older SQLite tables may retain INTEGER affinity. Verify actual legacy schema and preserve opaque text IDs during migration. |
| App configuration | `extension_registry`, `schema_migrations`, `ebook_chapters` | Determine whether each table is global configuration, user-owned, or content catalog before assigning access policies. |

This is a source inventory, not a guarantee that every feature currently writes successfully. The legacy code has schema drift that must be resolved before data movement.

## 3. Migration blockers discovered

### A. Identity type mismatch
- Legacy `users.id` is TEXT, generated with `secrets.token_hex(16)`.
- Separate Phase 1 `modules/storage.py` uses INTEGER auto-increment IDs and a different schema.
- Do not join these identities by numeric coercion or email alone.
- Create an explicit mapping from Supabase Auth UUID to exact legacy text ID, after verified account linking.

### B. Password authentication
- Legacy account passwords are stored using the app's custom `hash_secret` / `verify_secret` flow with a per-user salt.
- Do not copy legacy password hashes into a public profile table or assume they can be imported as Supabase Auth credentials.
- Choose and test a supported account migration route: a reviewed custom-hash import if the provider explicitly supports the exact algorithm/format, or verified email account linking followed by a secure password reset/re-enrollment.
- Until this is tested, preserve the old authentication path in isolated staging and do not cut over sign-in.

### C. Schema inconsistencies
- The main `appointment_requests` definition uses TEXT IDs/user IDs and a narrow set of columns; a later initializer expected INTEGER IDs/user IDs and consultation/payment columns. SQLite `CREATE TABLE IF NOT EXISTS` does not reconcile the existing table. The staging app now adds missing consultation/payment columns without rebuilding or deleting existing rows, preserves compatibility with either TEXT or INTEGER primary-key layouts, generates IDs for TEXT-key tables, and binds create/read operations to the authenticated account. Runtime tests cover both historical layouts and account isolation. Existing database copies still need the read-only schema audit before any external migration.
- `staff_members`, `staff_tasks`, and `research_projects` previously declared INTEGER account references although legacy account IDs are opaque TEXT tokens. New staging-created tables now use TEXT for `user_id`, `assigned_to`, and `created_by`. Existing SQLite tables are intentionally not rebuilt automatically: regression tests verify old INTEGER-affinity layouts retain their rows and preserve non-numeric TEXT tokens under SQLite dynamic typing. A future external migration must inspect the real database and use a backed-up, explicit table migration if canonical SQL types are required.
- Staff operations are enforced by persisted role permissions in the staging app. Admin alone receives `manage_tasks` and `manage_projects`; Researchers can view projects and update only their own assigned task status; Moderators and Support Staff are limited to their assigned tasks. Task/project create, update, and delete helpers bind the acting ID to the authenticated session and check the relevant permission server-side. The staff directory query remains permission-gated and exposes role/status metadata only. Runtime tests cover role boundaries, identity spoofing, assignee scoping, and rejected unauthorized writes.
- `ai_messages` is declared with required `id` and `user_id`; the previous save helper omitted both. `ai_conversations` requires `id` and `updated_at`; the previous create helper omitted them. These write-path mismatches have now been corrected on `neurolens-staging-preview`: conversation/message IDs and timestamps are supplied, message ownership comes from the authenticated session, and message save/load checks conversation ownership. Regression tests cover persistence and cross-account denial. Existing database contents still require a disposable schema/data audit; this code fix does not repair old records or prove production history.
- Build a schema reconciliation report from a disposable copy of the staging database before writing conversion SQL.

### D. Private Vault key lifecycle
- `journal_entries.encrypted_content` is encrypted before storage.
- `journal_vault` stores PIN/recovery salts and hashes plus PIN/recovery-wrapped master-key material.
- Initial migration must copy encrypted journal payloads and wrapped-key material unchanged; do not decrypt and re-encrypt as part of a schema migration.
- Test a synthetic vault end-to-end before/after migration: PIN unlock, recovery-code unlock/recovery, journal decrypt, failed-attempt lockout, and account isolation.
- Do not log or export PINs, recovery codes, master keys, plaintext journal content, or password credentials.

## 4. Target architecture

### Identity
- Supabase Auth owns the sign-in identity and issues a UUID subject (`auth.uid()`).
- A private mapping table stores `auth_user_id UUID PRIMARY KEY REFERENCES auth.users(id)` and `legacy_user_id TEXT UNIQUE NOT NULL`.
- The mapping is created only by a trusted server-side account-linking process after the user proves control of the existing account and the verified email/identity checks pass.
- Never accept a client-supplied `legacy_user_id` as authorization evidence.
- Roles and staff permissions remain server-managed; do not let users self-assign privileged roles.

### Data access
- Every user-owned table includes `owner_id UUID NOT NULL REFERENCES auth.users(id)` (or an equivalent ownership key).
- Enable RLS on every table exposed through the Data API.
- Default-deny anonymous access. Grant only required operations to `authenticated`.
- Policies use `auth.uid() = owner_id` for per-user rows. Admin/staff access must use a separately reviewed server-side authorization model, not a broad client policy.
- Keep `service_role` and database connection secrets server-side only. Service-role access bypasses RLS and therefore requires explicit server-side ownership checks.
- Keep vault verifier/wrapped-key columns in a restricted table with the narrowest possible grants and policies. Do not include them in ordinary user profile or owner-dashboard views.

### App integration
- Introduce a repository/data-access interface behind the existing app functions. Keep UI/page code independent of SQLite/Postgres SQL.
- Implement a SQLite adapter first and a Supabase/Postgres adapter separately, with identical function contracts.
- Add an explicit staging feature flag for the new adapter; default remains SQLite until tests and owner acceptance pass.
- Never silently fall back from a failed Postgres request to an old SQLite database, as this can split writes and hide data loss.
- Use parameterized queries and transactions for multi-row changes, lockout counters, password/session generation updates, and vault recovery.

## 5. Staged rollout

1. **Freeze and inspect:** create a protected, synthetic-data copy of the staging SQLite database; record schema, row counts, foreign-key violations, and table definitions. Do not access production data.
2. **Reconcile:** resolve the appointment and AI message schema mismatches, and inspect legacy staff identity column types; document ownership for every table.
3. **Design migrations:** add versioned Supabase SQL migrations for schema, indexes, grants, RLS policies, and policy tests. Review SQL before applying it to any hosted project.
4. **Create staging project:** owner creates a separate Supabase staging project and adds only staging secrets to the staging host. No credentials in Git or chat.
5. **Test identity:** implement verified account linking and password migration/reset path with synthetic accounts. Confirm session revocation and login throttling behavior.
6. **Migrate synthetic data:** run repeatable, idempotent copy jobs against a disposable SQLite fixture; preserve legacy IDs and ciphertext. Record counts/checksums without recording private content.
7. **Run parity tests:** verify CRUD, cross-account denial, roles, audit, appointments, AI history, vault unlock/recovery, and lockout concurrency.
8. **Backup/restore:** take a staging backup and restore it into a separate staging project/database. Re-run critical security and vault tests.
9. **Shadow validation:** compare read results in staging without dual-writing user data. Do not use unreviewed dual-write behavior.
10. **Owner acceptance and cutover:** require explicit approval, documented rollback, and a tested point-in-time recovery plan before changing the active data adapter.
11. **Retire legacy storage:** only after an agreed retention period, verified backups, and a separately approved migration completion decision.

## 6. Required automated tests

- RLS tests for SELECT/INSERT/UPDATE/DELETE for `anon` and `authenticated` roles, including two-user isolation.
- Negative tests proving user A cannot read or mutate user B's profile, messages, challenge results, bookmarks, appointments, or journal records.
- Account-linking tests: verified identity, duplicate mapping rejection, legacy ID exact preservation, account deactivation, and session-generation revocation.
- Password migration tests using the exact legacy hash format; no credential downgrade or plaintext handling.
- Private Vault tests: encrypted payload unchanged, PIN unlock, recovery path, atomic lockout, rollback on failure, and master-key continuity.
- Staff/owner authorization tests with inactive staff and forged IDs.
- Migration idempotency, row-count/checksum, foreign-key, rollback, backup/restore, and restart tests.
- Tests must run against a local disposable Supabase stack or isolated staging project, never production.

## 6A. RLS policy review artifact

Before writing executable SQL, review the table-by-table authorization and negative-test matrix in [SUPABASE_RLS_POLICY_MATRIX.md](SUPABASE_RLS_POLICY_MATRIX.md). That matrix is design-only and does not assert that any hosted RLS policy is active or tested.

## 7. Backup and plan considerations

Supabase documents daily database backups for Pro, Team, and Enterprise plans; free-tier projects should regularly export data using the CLI and maintain off-site backups. Database backups do not include Storage API objects. Select a plan only after defining recovery-point and recovery-time needs, and separately back up any Storage objects if later introduced.

Do not assume backups are configured until the project plan, retention, restore access, and an actual restore test have been confirmed.

## 8. Explicit non-actions and release gates

- No Supabase project was created or connected by this work.
- No database schema was applied to any remote project.
- No user data, passwords, PINs, vault keys, journal entries, AI conversations, or production secrets were copied.
- No live application, `main` branch, or production database was changed.
- The current local SQLite database is not made durable by the `NEUROLENS_DB_PATH` setting on Streamlit Community Cloud.
- Keep the release decision **HOLD** until external storage is connected, schema mismatches are resolved, RLS and integration tests pass, and backup/restore is demonstrated.

## 9. Official references

- Supabase Database overview: https://supabase.com/docs/guides/database/overview
- Supabase Row Level Security: https://supabase.com/docs/guides/database/postgres/row-level-security
- Supabase database migrations: https://supabase.com/docs/guides/deployment/database-migrations
- Supabase database backups: https://supabase.com/docs/guides/platform/backups
- Supabase production security checklist: https://supabase.com/docs/guides/security/production-checklist
