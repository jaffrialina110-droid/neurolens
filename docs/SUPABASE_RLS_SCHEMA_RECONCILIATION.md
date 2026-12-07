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
| `staff_tasks` | Assigned work and creator IDs | Server-side authorization; assigned-task scope and role permission checks. |
| `research_projects` | Project metadata and creator ID | Role-gated; do not trust submitted creator or role IDs. |
| `extension_registry` | Global feature/extension configuration | Server-only writes; expose only explicitly approved non-secret fields. |
| `schema_migrations` | Internal migration metadata | Server/deployment-only; not a user-facing table. |

### Source-level caveats
- `tests/test_ebook_metadata_migration.py` and `tests/test_ebook_repository.py` use in-memory SQLite databases to test per-account metadata encryption migration, idempotency, rollback on encryption failure, ciphertext-only new records, wrong-key fail-closed behavior, migration-error fail-closed loading (no legacy plaintext fallback), account-scoped reads/deletes, and the fresh-schema initializer. These tests validate the exercised repository/migration paths; they do not establish the columns or migration state of a hosted/runtime database.
- `tests/test_appointment_schema_runtime.py` executes the extracted appointment functions against disposable temporary SQLite databases. It covers both a legacy TEXT primary-key table and a legacy INTEGER PRIMARY KEY table, verifies additive columns and existing-row preservation, checks account-scoped create/read behavior, and confirms appointment creation/reading fail closed when an additive schema repair fails. These tests validate the tested code paths, not the schema of any hosted or user database.
- `appointment_requests` is declared more than once with different column sets. The later `initialize_appointment_table()` path attempts additive `ALTER TABLE ... ADD COLUMN` operations for `message`, `fee`, `payment_status`, and `appointment_status`; SQLite `CREATE TABLE IF NOT EXISTS` does not reconcile an existing table, and additive upgrades may not have run on every existing database. Do not generate final PostgreSQL columns from one declaration alone or assume every runtime has the expanded set. The insert helper also contains a compatibility branch for an existing `INTEGER PRIMARY KEY` id, while the current declaration uses a TEXT id. The synthetic runtime tests exercise both variants; the primary-key type in any actual hosted/runtime database remains unverified.
- `ebook_chapters` is initialized by `modules/ebook_repository.py`, imported and used by `app.py`. Its schema is therefore source-verified, but the runtime database's actual columns and the metadata-encryption migration state still require inspection on a disposable synthetic database.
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
