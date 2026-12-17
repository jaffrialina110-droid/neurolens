# NeuroLens RLS schema reconciliation audit

**Status:** source-code audit only; no database was opened, no SQL was executed, and no Supabase project was contacted.
**Branch:** `neurolens-staging-preview`
**Reviewed sources:** `app.py`, `modules/storage.py`, `modules/legacy_friend_store.py`, `modules/friend_minigames.py`, `modules/ebook_repository.py`, and the RLS policy matrix.
**Purpose:** identify schema families and policy-matrix omissions before any executable migration is authored.

## 1. Active legacy SQLite schema family

The following tables have CREATE TABLE declarations in `app.py`. Their account identity is the legacy TEXT `users.id` unless otherwise noted.

| Table | Ownership / sensitivity | RLS design requirement |
|---|---|---|
| `users` | Account record; includes password hash/salt, role, active state, session generation | Never expose credential or authorization columns through a general profile API. Public profile fields require a separate allowlist/view. |
| `user_settings` | One row per legacy user | Own-row access only; language preference is not a public profile field by default. |
| `ai_conversations` | User-owned conversation metadata | Own-row access; no client-supplied owner identity. |
| `ai_messages` | User-owned content, also linked to conversation | Enforce both message owner and parent conversation owner; prevent cross-owner message insertion. |
| `challenge_results` | User-owned scores/details | Own-row access; details may be personal. |
| `journal_entries` | Encrypted private journal ciphertext | Own-row access only; preserve ciphertext; no routine staff/dashboard read. |
| `personal_healing_entries` | Encrypted Personal Healing records | Own-row access only; distinct from Phase 1 plaintext journal schema. |
| `ebook_chapters` | Account-owned eBook chapters; content and migrated title/category metadata are encrypted | Own-row access; preserve ciphertext and validate user ownership on every operation. |
| `research_bookmarks` | User-owned saved research metadata | Own-row access. |
| `appointment_requests` | User-owned requests and contact/purpose/payment fields; duplicate historical declarations exist | Own-row access; staff visibility must be field- and role-specific. Resolve actual deployed columns first. |
| `audit_logs` | Operational audit events, optionally associated with a user | No direct user table access; narrowly scoped audited security-reader access. |
| `login_rate_limits` | Identifier digest and lockout state | Server-only; never expose through Data API. |
| `journal_vault` | PIN/recovery verifier and wrapped-key material | Restricted server-side flow only; no broad SELECT or ordinary profile access. |
| `private_vault_lockouts` | Per-user security lockout state | Server-only security operation; no direct client access. |
| `staff_members` | Staff role/status linked to legacy TEXT user ID | No self-assigned role; server-side persisted role and active-status checks. |
| `staff_role_audit_events` | Staff role assignment, change, reactivation, and deactivation events; actor and target account IDs | Owner-only server-side read; no client Data API exposure. Define retention and pseudonymization. SQLite append-only triggers protect ordinary SQL paths but are not tamper-proof against database administrators. |
| `staff_tasks` | Assigned work and creator IDs | Server-side authorization; assigned-task scope and role permission checks. |
| `research_projects` | Project metadata and creator ID | Role-gated; do not trust submitted creator or role IDs. |
| `extension_registry` | Global feature/extension configuration | Server-only writes; expose only explicitly approved non-secret fields. |
| `schema_migrations` | Internal migration metadata | Server/deployment-only; not a user-facing table. |

### Source-level caveats
- `tests/test_ebook_metadata_migration.py` and `tests/test_ebook_repository.py` use in-memory SQLite databases to test per-account metadata encryption migration, idempotency, rollback on encryption failure, ciphertext-only new records, wrong-key fail-closed behavior, migration-error fail-closed loading (no legacy plaintext fallback), account-scoped reads/deletes, and the fresh-schema initializer. These tests validate the exercised repository/migration paths; they do not establish the columns or migration state of a hosted/runtime database.
- `tests/test_appointment_schema_runtime.py` executes the extracted appointment functions against disposable temporary SQLite databases. It covers both a legacy TEXT primary-key table and a legacy INTEGER PRIMARY KEY table, verifies additive columns and existing-row preservation, checks account-scoped create/read behavior, and confirms appointment creation/reading fail closed when an additive schema repair fails. These tests validate the tested code paths, not the schema of any hosted or user database.
- `appointment_requests` is declared more than once with different column sets. The later `initialize_appointment_table()` path attempts additive `ALTER TABLE ... ADD COLUMN` operations for `message`, `fee`, `payment_status`, and `appointment_status`; SQLite `CREATE TABLE IF NOT EXISTS` does not reconcile an existing table, and additive upgrades may not have run on every existing database. Do not generate final PostgreSQL columns from one declaration alone or assume every runtime has the expanded set. The insert helper also contains a compatibility branch for an existing `INTEGER PRIMARY KEY` id, while the current declaration uses a TEXT id. The synthetic runtime tests exercise both variants; the primary-key type in any actual hosted/runtime database remains unverified.
- `ebook_chapters` is initialized by `modules/ebook_repository.py`, imported and used by `app.py`. Its schema is therefore source-verified, but the runtime database's actual columns and the metadata-encryption migration state still require inspection on a disposable synthetic database.
- `staff_role_audit_events` is created by the legacy app's staff initializer. Role mutations and event insertion are committed in one SQLite transaction; the Owner Control Center exposes the history only after owner reauthorization. The table currently has no foreign keys, so actor/target retention and pseudonymization policy must be decided before account closure or identity deletion. Its SQLite triggers are not a cryptographic or administrator-proof immutability guarantee.
- `modules/legacy_friend_store.py` creates `friend_report_moderation_events` and `friend_report_appeal_events` as audit records. Both now have SQLite triggers rejecting ordinary UPDATE/DELETE statements; these triggers are not tamper-proof against database administrators or direct database-file modification. Neither event table has a report/appeal foreign key, so related report/appeal deletion does not automatically erase its audit history. **Lifecycle conflicts to resolve:** (1) `friend_report_moderation_events.moderator_id` currently has `ON DELETE CASCADE`, while the audit table's DELETE trigger rejects row deletion. A moderator account deletion that cascades to this event may therefore be rejected by SQLite rather than completing; a staging regression test now records this behavior. (2) `friend_report_appeal_events.reviewer_id` has no foreign key, so deleting a reviewer does not automatically remove or pseudonymize that identifier in retained events; meanwhile, `friend_report_appeals.reviewer_id` uses `ON DELETE SET NULL`, so the operational appeal row loses the reviewer link while the append-only event retains the original ID. A staging regression test records this split behavior. Reporter-deletion regression tests verify that both moderation and appeal audit events remain after the parent report (and, for appeals, the operational appeal row) is cascaded away; retained event rows therefore may contain report/appeal identifiers after those operational records no longer exist. These are observed SQLite behaviors, not an approved retention policy. The history-list functions re-check persisted active staff membership on each read; a new staging regression test verifies that setting a moderator's staff status to inactive immediately blocks access to both moderation and appeal audit histories. This is application-layer authorization in the isolated module, not proof of a deployed UI/API access boundary. Moderator-level audit-history reads are now limited to events authored by that moderator; owner/admin-level readers retain the full history. This reduces cross-moderator exposure of case identifiers and private notes, but there is not yet an assignment-based case workflow or a deployed production access boundary. A regression test checks two moderators cannot see each other's moderation or appeal events while an owner can see both. Both history readers enforce a maximum page size of 100 and reject booleans, strings, floats, zero, and out-of-range values; a new regression test covers invalid limits. The pending moderation and appeal queues now exclude cases where the authenticated moderator is the reporter or reported account; a regression test verifies those cases remain pending but are not disclosed to the involved moderator. This is a conflict-of-interest safeguard, not a substitute for assignment-based case access or a complete production authorization layer. Moderation history can expose moderator notes and, while the parent report exists, reporter/reported account IDs and report category/status. Appeal history exposes reviewer notes and retained appeal/report/reviewer identifiers. These are sensitive moderation records: production access should be limited to authorized case-handling roles, logged where appropriate, and governed by a data-controller-approved retention and disclosure policy. Before account closure is enabled, the data controller must choose and document retention periods, access rules, and a consistent approach to pseudonymizing or retaining actor identifiers; then implement and test the corresponding migration. These module-created tables are outside the `app.py` table count above.
- This list records declarations found in source, not proof that every table exists in any particular runtime database.

## 2. Isolated Phase 1 SQLite schema family — do not merge

`modules/storage.py` defines a separate SQLite schema with INTEGER auto-increment user IDs. It contains:

- `users`, `user_profiles`
- `posts`, `comments`, `reactions`
- `journal_entries` (plaintext content schema)
- `appointments`
- `activity_log`, `research_notes`

These tables are not the active legacy TEXT-ID schema. In particular, Phase 1 `journal_entries` is not interchangeable with legacy encrypted `journal_entries` or `personal_healing_entries`. Keep the databases and identity domains separate until a separately reviewed integration plan explicitly maps them.

If these tables are ever exposed through Supabase Data API, they need their own table-by-table ownership policies and tests; the current legacy RLS matrix does not automatically cover them.

## 3. NeuroSocial schema family — currently isolated/unwired

The reviewed service modules declare:

| Table | Relationship | Required policy shape |
|---|---|---|
| `friend_request_preferences` | One row per user | User reads/updates own preferences only; discovery defaults off. |
| `friend_requests` | Requester and recipient | Each party sees only their own side; state transitions restricted to recipient/requester and valid pending state. |
| `friend_request_events` | Requester and recipient | No general client read; rate-limit/security service only. |
| `friend_reports` | Reporter and reported account | Reporter may see only an appropriately limited own submission status; report details and moderation fields are restricted to authorized reviewers. |
| `friendships` | Pair of user IDs | Only either participant may see the friendship; writes only through validated accept/remove flows. |
| `friend_blocks` | Blocker and blocked account | Only blocker may inspect/manage their block list; blocked party cannot enumerate blockers. |
| `friend_game_sessions` | Challenger and opponent | Only participants may access their game; challenge and answer transitions must be validated server-side. |

The NeuroSocial page adapter is not wired into the app entry point. These tables must not be treated as deployed or user-accessible. Before wiring, add explicit policy coverage, two-account tests, moderation workflow review, and a verified connection factory. A submitted report is not evidence of moderation review.

## 4. Required RLS matrix additions before SQL authoring

1. Add `personal_healing_entries` explicitly and distinguish it from both journal schema families.
2. Add the seven NeuroSocial tables as a future/unwired policy section, not as currently enabled functionality.
3. Add Phase 1 schema as a separate identity/database family and explicitly exclude it from legacy migration until identity mapping is designed.
4. Inspect the actual `appointment_requests` schema from a separately supplied disposable database copy, including whether each additive column migration has been applied; existing synthetic tests do not establish the hosted/runtime schema.
5. Inspect the actual `ebook_chapters` runtime columns and encryption-metadata migration state from a separately supplied disposable database copy before defining its PostgreSQL representation; existing in-memory repository tests do not establish hosted/runtime state.
6. Define column-level exposure rules for `users`, staff metadata, appointments, reports, and vault data.
7. Review grants and Data API exposure in addition to RLS policies. RLS alone does not make privileged columns safe to expose.

## 5. Release gate

**HOLD.** This audit is not a runtime database inspection, migration, policy deployment, or security certification. No hosted database or user data was accessed. Keep the active SQLite app, `main`, and live deployment unchanged. Next implementation gate: obtain a disposable synthetic database copy, reconcile exact table definitions and foreign keys, then author SQL and automated two-account tests against a local disposable Supabase stack.


## 6. Source-confirmed column contract (not a runtime schema)

The following column inventory is transcribed from the current staging source declarations. It is intended to make the next migration review concrete; it is **not** a claim about any existing SQLite file or hosted database. Confirm every item against a separately supplied disposable database copy before writing executable PostgreSQL DDL.

| Table | Source-declared columns | Migration / access notes |
|---|---|---|
| `users` | `id TEXT PK`, `username TEXT UNIQUE NOT NULL`, `email TEXT UNIQUE NOT NULL`, `password_hash TEXT NOT NULL`, `password_salt TEXT NOT NULL`, `display_name TEXT NOT NULL`, `role TEXT NOT NULL DEFAULT 'user'`, `created_at TEXT NOT NULL`, `active INTEGER NOT NULL DEFAULT 1`, `session_generation INTEGER NOT NULL DEFAULT 0` | Keep legacy TEXT identity opaque. Password and authorization fields must never be included in a general user/profile response. Do not assume the custom password hash can be imported into a new auth provider without a verified migration/reset design. |
| `user_settings` | `user_id TEXT PK`, `language TEXT DEFAULT 'English'`, `created_at TEXT NOT NULL` | One-to-one user row; FK to `users(id)`. |
| `ai_conversations` | `id TEXT PK`, `user_id TEXT NOT NULL`, `title TEXT`, `created_at TEXT NOT NULL`, `updated_at TEXT NOT NULL` | User ownership must be derived from authenticated identity, not request payload. |
| `ai_messages` | `id TEXT PK`, `conversation_id TEXT NOT NULL`, `user_id TEXT NOT NULL`, `role TEXT NOT NULL`, `content TEXT NOT NULL`, `created_at TEXT NOT NULL` | Source declares FKs to both conversation and user. Enforce that the parent conversation and message belong to the same authenticated account. |
| `challenge_results` | `id TEXT PK`, `user_id TEXT NOT NULL`, `challenge_type TEXT NOT NULL`, `score REAL DEFAULT 0`, `details TEXT`, `created_at TEXT NOT NULL` | User-owned results; treat details as personal data. |
| `journal_entries` | `id TEXT PK`, `user_id TEXT NOT NULL`, `encrypted_content TEXT NOT NULL`, `created_at TEXT NOT NULL`, `updated_at TEXT NOT NULL` | Preserve ciphertext byte-for-byte during migration; no routine staff/owner content access. |
| `personal_healing_entries` | `id TEXT PK`, `user_id TEXT NOT NULL`, `encrypted_content TEXT NOT NULL`, `created_at TEXT NOT NULL` | Separate private dataset and access boundary; do not merge with Phase 1 plaintext journal entries. |
| `research_bookmarks` | `id TEXT PK`, `user_id TEXT NOT NULL`, `title TEXT NOT NULL`, `article_url TEXT`, `created_at TEXT NOT NULL` | User-owned metadata; validate URLs separately at application boundary. |
| `journal_vault` | `user_id TEXT PK`, `pin_salt TEXT NOT NULL`, `pin_hash TEXT NOT NULL`, `recovery_salt TEXT NOT NULL`, `recovery_hash TEXT NOT NULL`, `pin_wrapped_key TEXT NOT NULL`, `recovery_wrapped_key TEXT NOT NULL`, `created_at TEXT NOT NULL` | Sensitive verifier and wrapped-key material; deny direct Data API access. Only a narrowly scoped server-side vault flow may operate on it. |
| `private_vault_lockouts` | `user_id TEXT PK`, `failed_attempts INTEGER NOT NULL DEFAULT 0`, `locked_until TEXT`, `updated_at TEXT NOT NULL` | Server-only security state; never expose as a user-editable table. |
| `appointment_requests` | Initial declaration: `id TEXT PK`, `user_id TEXT NOT NULL`, `purpose TEXT NOT NULL`, `preferred_date TEXT`, `preferred_time TEXT`, `contact_method TEXT`, `status TEXT NOT NULL DEFAULT 'pending'`, `created_at TEXT NOT NULL`. Later declaration additionally lists `message TEXT`, `fee TEXT`, `payment_status TEXT DEFAULT 'Not paid'`, `appointment_status TEXT DEFAULT 'Pending'` and omits `status`. | Do not collapse `status` and `appointment_status` or infer a universal shape. The initializer attempts additive upgrades for four columns; inspect actual copy and application read/write paths before deciding canonical PostgreSQL fields. |
| `staff_members` | `id INTEGER PK AUTOINCREMENT`, `user_id TEXT NOT NULL UNIQUE`, `role TEXT NOT NULL`, `status TEXT DEFAULT 'active'`, `created_at TEXT NOT NULL` | Staff row ID is integer, but account identity remains TEXT. Never let clients self-assign role/status. |
| `staff_tasks` | `id INTEGER PK AUTOINCREMENT`, `title TEXT NOT NULL`, `description TEXT DEFAULT ''`, `category TEXT DEFAULT 'General'`, `assigned_to TEXT`, `status TEXT DEFAULT 'Pending'`, `created_by TEXT`, `created_at TEXT NOT NULL`, `updated_at TEXT NOT NULL` | Assignment and creator are account IDs; authorization must be checked server-side for every read and mutation. |
| `research_projects` | `id INTEGER PK AUTOINCREMENT`, `title TEXT NOT NULL`, `description TEXT DEFAULT ''`, `status TEXT DEFAULT 'Planning'`, `created_by TEXT`, `created_at TEXT NOT NULL` | Creator identity and role must be resolved from trusted session/database state. |
| `extension_registry` | `extension_key TEXT PK`, `display_name TEXT NOT NULL`, `description TEXT DEFAULT ''`, `status TEXT DEFAULT 'Planned'`, `enabled INTEGER DEFAULT 0`, `updated_at TEXT NOT NULL` | Server/deployment-controlled writes; expose only approved non-secret fields. |
| `schema_migrations` | `version INTEGER PK`, `description TEXT NOT NULL`, `applied_at TEXT NOT NULL` | Deployment-only metadata; no user-facing Data API access. |

### eBook chapter source schema and encryption transition

The repository initializer declares `ebook_chapters` with `id TEXT PRIMARY KEY`, `user_id TEXT NOT NULL`, `chapter_title TEXT NOT NULL`, `category TEXT DEFAULT 'Personal Writing'`, nullable `encrypted_title TEXT` and `encrypted_category TEXT`, `encrypted_content TEXT NOT NULL`, and `created_at TEXT NOT NULL` / `updated_at TEXT NOT NULL`; `user_id` references `users(id)`.

The metadata migration adds the two ciphertext columns if missing, migrates one account at a time inside a savepoint, writes ciphertext before clearing legacy plaintext, and rolls back on failure. A row with only one ciphertext metadata field is rejected. Already-populated ciphertext is not treated as verified merely because both columns are non-empty. Repository loading does not fall back to plaintext when migration fails. PostgreSQL design must preserve these fail-closed semantics and must not expose the legacy plaintext metadata columns through client APIs. The actual per-account migration state must still be inspected from the disposable copy.

### Foreign-key and database-engine differences

- SQLite connection setup in the active app explicitly enables `PRAGMA foreign_keys = ON`; a PostgreSQL migration must translate the actual declared relationships and verify orphan-free data before constraints are enforced.
- Several source tables have no declared foreign key even where a `user_id`, `created_by`, or `assigned_to` column is present. Do not silently infer that the runtime database has a constraint; decide and document any new constraints as migration changes.
- SQLite affinity, TEXT timestamps, INTEGER booleans, and AUTOINCREMENT semantics are not one-to-one PostgreSQL types. Define UTC/time-zone handling, boolean conversion, ID mapping, uniqueness, nullability, and sequence strategy explicitly.
- This contract is based on source declarations only. A schema audit report from a protected disposable copy remains mandatory before executable migration SQL is authored.
### Appointment request runtime-path contract (source-only)

The active app has two separate initialization paths for the same table:

- The general `initialize_database()` declaration creates the narrow table with a TEXT primary-key `id` and a legacy `status TEXT NOT NULL DEFAULT 'pending'` column.
- `initialize_appointment_table()` later calls `CREATE TABLE IF NOT EXISTS` with the expanded consultation fields (`message`, `fee`, `payment_status`, and `appointment_status`). Because the table already exists, that statement does not replace or reconcile the first declaration. The helper then adds those four fields individually when missing and verifies that its required expanded-column set exists.
- Consequently, the normal fresh-app initialization sequence is expected from source to retain the original `status` column while adding `appointment_status`; the code does not copy values between them or define them as aliases. A separate historical database may have a different combination, so this is not a runtime-schema assertion.
- `create_appointment_request()` writes `appointment_status = 'Pending'` and `payment_status = 'Not paid'`. It does not write the legacy `status` field. The user-facing appointment page reads and displays `appointment_status` and `payment_status`; it does not display the legacy `status` value.
- `get_user_appointments()` selects `*` but scopes the query to the authenticated user's ID after checking that the requested ID matches the authenticated session. A future API should replace `SELECT *` with an explicit safe column allowlist and derive ownership from the authenticated principal.
- The insert helper supports both a TEXT primary-key ID (generated by the app) and an older INTEGER primary-key ID (generated by SQLite). Preserve this compatibility only if a verified runtime fixture requires it; do not choose a PostgreSQL primary-key strategy from this branch alone.

**Migration decision:** do not merge `status` and `appointment_status`, infer a conversion rule, or discard either field until a disposable synthetic fixture captures the intended historical variants and the application owner confirms the canonical appointment lifecycle. Treat payment status and appointment lifecycle as separate state machines. Any future migration must define allowed transitions, who may perform each transition, audit requirements, and tests for pending, confirmed, cancelled, completed, and payment/refund states before SQL is authored.
