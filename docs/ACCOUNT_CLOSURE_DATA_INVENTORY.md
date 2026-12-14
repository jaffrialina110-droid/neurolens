# Legacy Account Closure — Data Ownership Inventory

**Branch:** `neurolens-staging-preview`  
**Status:** source inventory; no deletion workflow implemented  
**Scope:** table definitions and account-related write/query paths in the legacy `app.py` source inspected on 2026-12-09. This is not a live database inventory and does not establish that every runtime extension table has been found.

## Purpose

Do not implement account closure by deleting only the `users` row or by assuming foreign-key cascades. The legacy schema contains account-owned records, private encrypted records, attribution records, and global platform metadata. A deletion workflow needs an explicit policy for each category, a transaction/rollback strategy, and backup-retention handling.

## Tables found in the inspected legacy `app.py`

The source contains 19 `CREATE TABLE IF NOT EXISTS` definitions:

| Table | Account relationship visible in source | Closure review |
|---|---|---|
| `users` | Primary account identity; text ID | Account identity. Closure must be re-authorized and audited without retaining secrets. |
| `user_settings` | `user_id` primary key and FK to users | Account preference; candidate for deletion with account closure. |
| `ai_conversations` | Direct `user_id` column; no FK shown in its definition | Account-owned conversation metadata; inspect all dependent messages before deletion. |
| `ai_messages` | `user_id` and `conversation_id`; FKs to users and conversations | Account-associated message content; retention/deletion policy required. |
| `challenge_results` | Direct `user_id` and FK to users | Account activity/result data; candidate for deletion or disclosed anonymization. |
| `journal_entries` | Direct `user_id` and FK to users; encrypted content | Highly private encrypted content; explicit deletion and backup propagation required. |
| `personal_healing_entries` | Direct `user_id` and FK to users; encrypted content | Highly private encrypted content; explicit deletion and backup propagation required. |
| `research_bookmarks` | Direct `user_id` and FK to users | Account-owned saved references; candidate for deletion. |
| `appointment_requests` | Direct `user_id` and FK to users | May have operational, dispute, or legal retention needs; policy must be decided before deletion. |
| `audit_logs` | Nullable `user_id`; no FK shown | Security/accountability record. Define minimization or pseudonymization and retention; do not blindly erase audit evidence. |
| `login_rate_limits` | Identifier digest primary key; no user FK | Login identifier throttling state. It is not directly linked to a user ID; define safe cleanup without exposing/reconstructing identifiers. |
| `journal_vault` | `user_id` primary key and FK to users | Private-vault key material/wrapped key metadata; deletion must be coordinated with encrypted journal records and recovery policy. |
| `private_vault_lockouts` | `user_id` primary key and FK to users | Security throttling state; candidate for cleanup after account closure is finalized. |
| `staff_members` | Unique `user_id`; no FK shown | Staff identity/role assignment. Requires privileged-account deactivation and audit policy, not ordinary user deletion assumptions. |
| `staff_role_audit_events` | Actor and target user IDs; no FKs shown | Owner-only role assignment/revocation history. Define retention, pseudonymization, and lawful deletion handling; do not assume append-only SQLite triggers are tamper-proof. |
| `staff_tasks` | `assigned_to` and `created_by` text references; no FK shown | Assignment and authorship history. Reassign, retain with pseudonymization, or delete only under an explicit operational policy. |
| `research_projects` | `created_by` text reference; no FK shown | Project authorship/ownership history; decide transfer/retention before closing a creator account. |
| `extension_registry` | Global extension metadata in inspected definition | Platform-level registry; not identified as user-owned. |
| `schema_migrations` | Global migration metadata in inspected definition | Platform-level migration history; not user-owned. |

## Important schema observations

- The inspected user-related foreign keys do not declare `ON DELETE CASCADE`. In particular, `personal_healing_entries.user_id` references `users(id)` without cascade behavior.
- Several account relationships are plain text columns without declared foreign keys, including `ai_conversations.user_id`, staff task attribution/assignment, and research project authorship.
- Deleting a parent account row alone is therefore not a safe or complete account-closure strategy.
- The app source also creates tables in separate initialization functions. This inventory includes the 19 table definitions found in `app.py`; it is not proof that modules, plugins, future extensions, or a hosted database contain no additional account-related tables.
- The source's current individual Personal Healing deletion path is not an account-closure flow and does not erase backups, snapshots, logs, or other copies.

## Existing access-revocation controls are not account closure

- `require_login()` rechecks the authoritative `users.active` flag and `session_generation`; an inactive account or stale generation causes the current session to be rejected and account-scoped session caches/private session state to be cleared.
- Password change increments `session_generation`, revoking previously issued browser sessions. This is an existing credential-change control, not a user-requested account deletion workflow.
- Owner UI includes `deactivate_staff_member()`, which changes a row in `staff_members` to inactive. That operation revokes staff role access; it does not delete the account and is not equivalent to setting the account's `users.active` flag to inactive.
- In the inspected legacy `app.py`, no end-user account-close/delete route or `DELETE FROM users` workflow was found. This is a source inspection result, not a guarantee about uninspected modules or hosted extensions.

## Required closure policy decisions

Before implementation, product/legal owners must decide and document:

1. Which account types can be closed by self-service, and what additional verification is required for staff/owner accounts.
2. Whether closure is immediate, delayed by a disclosed grace period, or subject to a lawful retention hold.
3. The disposition of private journal and Personal Healing records, AI conversations/messages, progress/challenge data, bookmarks, and settings.
4. The handling of appointments, audit/security logs, staff task history, and research project ownership/attribution.
5. Whether users can export eligible records before closure.
6. How backups and snapshots expire, how deletion propagates, and how restore procedures prevent deleted records from silently reappearing.
7. What happens if any deletion step fails: the operation must not leave an ambiguous half-closed account that can still authenticate or access private data.

## Safe implementation sequence

- Build a complete schema inventory from a disposable synthetic database and reconcile it with this source list.
- Approve a table-by-table retention/deletion matrix and account-closure confirmation text.
- Design a server-side, re-authorized closure service with explicit dependency ordering and transaction boundaries.
- Make authentication/session revocation effective before any destructive data operation.
- Add tests for two-account isolation, staff/owner protections, partial failure/rollback, private-data non-disclosure, orphan detection, and retry safety.
- Test backup/restore and deletion propagation using synthetic data in isolated staging.
- Do not run closure against production or real user records until hosted staging, durable storage, backup/restore, and explicit owner approval gates are satisfied.

## Current decision

**HOLD — no account-closure code or schema migration is implemented by this inventory.** No production database, live user records, credentials, or hosted staging database were accessed or changed.

## 2026-12-14 source re-verification

Read-only inspection of `app.py` at source revision
`4471ab46de24a19b9a6f71f675afb5632b380d2f` reconfirmed:

- The `users` table has `active` and `session_generation` fields.
- The only account-table mutations found in this pass were password-change
  session-generation increment and session-generation revocation. No
  `DELETE FROM users`, account-deactivation update, or end-user account-close
  function/route was found in `app.py`.
- The inspected foreign-key declarations for account-owned records do not
  specify `ON DELETE CASCADE`. For example, `personal_healing_entries`,
  `journal_entries`, `user_settings`, `journal_vault`, and
  `private_vault_lockouts` reference `users(id)` without cascade behavior.
- `ai_conversations.user_id` is a plain account identifier in its table
  definition; dependent `ai_messages` reference both conversation and user.
  Deletion ordering and transaction behavior therefore need explicit design.

This is a source-level re-verification of the legacy app entry point, not a
complete runtime-module or hosted-schema inventory. It does not establish the
absence of account deletion behavior in every external extension or deployed
environment. The implementation decision remains **HOLD**; no deletion code,
migration, database operation, or deployment was performed.


## 2026-12-14 module and migration follow-up

A second read-only pass inspected selected runtime modules and all nine PostgreSQL migration filenames on `neurolens-staging-preview`. This expands the inventory but still does not constitute a live database/schema dump.

### Additional SQLite module schema

- `modules/storage.py` defines a separate SQLite schema with its own integer-keyed `users` table, `user_profiles`, `posts`, `comments`, `reactions`, `journal_entries`, `appointments`, `activity_log`, and `research_notes`.
- In that module schema, the listed child tables reference its local `users(id)` with `ON DELETE CASCADE`; comments/reactions also cascade from posts.
- This is a distinct schema from the legacy `app.py` schema (the user ID type differs). Do not assume it is the active account store or that its cascades protect the legacy app's records. The actual runtime wiring and database file/DSN must be verified before any closure operation.

### Private Ask Ayna module

- `modules/private_ask_ayna_store.py` creates `private_ask_ayna_conversations` and `private_ask_ayna_messages`.
- Both tables carry `user_id` references to `users(id)`, but the inspected declarations do not specify `ON DELETE CASCADE`.
- Messages also carry `conversation_id`; the inspected schema does not show a foreign key from messages to conversation headers. The store exposes owner-scoped conversation deletion, not whole-account closure.
- Therefore the account-closure design must explicitly cover both tables and define transactional deletion/rollback behavior. Do not infer that deleting a user or a conversation header automatically removes all messages.

### PostgreSQL NeuroSocial migrations

- Migrations 001, 002, 004, and 006 define account-linked friend graph, friend request preferences/events, reports, game sessions, identity links, and mutes. Several user references explicitly use `ON DELETE CASCADE` (including friend graph participants, game participants, identity links, and mutes).
- Migrations 005 and 008 add identity-link administration/audit and report-moderation/audit tables. The inspected audit tables use actor/target/reporter identifiers without all of them being declared as user foreign keys; their retention and pseudonymization require a separate policy.
- Migrations 003, 007, and 009 add behavior/integrity functions or constraints; they do not by themselves provide an end-user account-closure service.
- NeuroSocial's PostgreSQL data is a separate staging-oriented data plane. A closure workflow would need a coordinated, explicitly authorized transaction/compensation strategy across the legacy SQLite account store and the PostgreSQL service. No hosted database was accessed in this audit.


### PostgreSQL NeuroSocial table-level retention observations

A direct read of migrations 001, 002, 004, 005, 006, and 008 confirms 13 table definitions in the staging-oriented PostgreSQL schema:

- User-linked social state: `friend_request_preferences`, `friend_requests`, `friend_request_events`, `friend_reports`, `friendships`, `friend_blocks`, `friend_game_sessions`, `neurosocial_identity_links`, and `friend_mutes`.
- Privileged/audit state: `neurosocial_identity_link_admins`, `neurosocial_identity_link_audit`, `neurosocial_report_moderators`, and `neurosocial_report_moderation_audit`.

Important closure consequences from the declared schema:

- The nine user-linked tables above use cascading user references in their migration definitions. If the parent PostgreSQL `users` row is deleted, those social records are eligible for automatic deletion.
- In particular, `friend_reports` cascades when either the reporter or reported account is deleted. This could remove a report relevant to another person's safety/moderation history. Before enabling account closure, the product owner must decide whether reports should instead be retained with minimized/pseudonymized reporter/subject references, subject to applicable policy.
- The two audit tables retain plain text identity values and actor/target identifiers rather than foreign keys to `users`. Their records are protected by append-only triggers for ordinary database roles. Account closure therefore does not automatically erase those identifiers, and any retention/pseudonymization policy must preserve the audit purpose without retaining unnecessary personal data.
- The two administrator allowlist tables store database-role names, not end-user account foreign keys; they are platform access-control configuration and should not be removed as part of an ordinary user closure.
- This is a migration-source schema inventory only. It does not prove that these migrations have been applied to a hosted database or that its current schema matches these definitions.



### Proposed account-closure retention matrix — NOT YET APPROVED

This is a product/security decision draft, not a legal determination and not executable deletion instructions. A product owner and qualified privacy/legal reviewer must approve the retention periods, exceptions, and user-facing notice before implementation.

| Data group | Tables / records | Proposed disposition on approved closure | Required guardrail |
|---|---|---|---|
| Core account and preferences | `users`, `user_settings` | Revoke sessions immediately; after any disclosed grace/hold, erase credentials and account profile fields or retain only a minimal non-identifying tombstone if strictly required | Preserve only a random closure receipt/reference; never retain passwords, tokens, recovery secrets, or unnecessary identifiers |
| Private writing and healing | `journal_entries`, `personal_healing_entries`, `journal_vault`, `private_vault_lockouts` | Delete encrypted entries and account-specific vault/recovery material after confirmation and hold checks | Verify record counts before/after; ensure key material is removed; test rollback and backup expiry; do not expose contents to staff |
| Private AI conversations | `private_ask_ayna_conversations`, `private_ask_ayna_messages` | Delete headers and messages together | Explicit transaction and dependency ordering; message rows have no inspected conversation FK, so delete by owner and conversation IDs; test injected failures |
| Standard AI history | `ai_conversations`, `ai_messages` | Delete user-owned conversations and messages unless a clearly disclosed, approved retention exception applies | Plain text ownership references and separate FKs require explicit owner-scoped deletion; no cascade assumption |
| Learning and engagement | `challenge_results`, progress/self-report records if present, `research_bookmarks` | Delete by default; retain only genuinely aggregated, non-reidentifiable statistics if separately approved | Search every extension table and analytics export; aggregation must resist re-identification |
| Appointments and payments | `appointment_requests`, payment-provider references, receipts, refunds/disputes if present | Close/cancel future appointments safely; retain only minimum transaction evidence required for accounting, refunds, chargebacks, or legal obligations | Do not delete financial evidence blindly; separate platform ledger from profile; document retention and access controls |
| Security and login controls | `audit_logs`, `login_rate_limits`, `private_vault_lockouts` | Remove transient throttling/lockout state when safe; retain minimized security events only for an approved period | Pseudonymize identifiers where feasible; restrict access; never keep raw credentials or secret tokens |
| Staff and owner identity | `staff_members`, `staff_role_audit_events` | Staff/owner accounts require a separate privileged offboarding workflow; revoke role access and transfer ownership before closure | Require elevated re-authentication and independent owner approval; preserve necessary role-change evidence |
| Work attribution and projects | `staff_tasks`, `research_projects` | Transfer active ownership/assignments; preserve or pseudonymize historical attribution only where needed | No silent orphaning; project collaborators must not lose access unexpectedly; approve transfer recipient |
| Global platform metadata | `extension_registry`, `schema_migrations` | Retain; these are not identified as user-owned | Do not include in user deletion batches |
| NeuroSocial relationship state | PostgreSQL friend requests/preferences/events, friendships, blocks, mutes, game sessions, identity links | Remove account-specific relationship and game state after closure; revoke identity link as part of access revocation | Coordinate with SQLite account status; use idempotent PostgreSQL step and verify no cross-account content is unintentionally lost |
| NeuroSocial reports | PostgreSQL `friend_reports` | **Do not apply the current automatic cascade without an approved safety-report policy.** Prefer retaining a minimized report record with carefully pseudonymized reporter/subject references only if policy/law permits | Protect other users' safety evidence; restrict moderation access; set a documented retention deadline and review process |
| NeuroSocial moderation/admin audit | PostgreSQL identity-link and report-moderation audit tables | Retain only the minimum audit trail required, with periodic review and pseudonymization where appropriate | Append-only triggers do not themselves establish lawful retention; prevent unnecessary personal identifiers and define controlled purge/expiry process |
| Backups and exports | Database snapshots, backups, logs, analytics, downloadable exports | Mark closure tombstone/denylist so restored backups cannot silently reactivate the account; expire copies under a documented schedule | Test restore-and-reapply deletion; disclose backup expiry window; track third-party processor deletion where supported |

#### Closure state machine proposal

1. **Requested:** user re-authenticates; explain what will be deleted, retained, transferred, and when.
2. **Restricted:** immediately revoke sessions and block new sign-in/private access; keep only the minimal closure workflow state.
3. **Review hold:** check open appointments, payment disputes, staff/owner roles, research ownership, and any approved legal/safety retention hold. Do not silently bypass unresolved items.
4. **Processing:** run owner-scoped, idempotent deletion/transfer steps; record counts and step outcomes without copying private content into logs.
5. **Verified:** confirm account cannot authenticate, private stores are inaccessible/deleted as approved, social state is handled, and retained records have expiry/review metadata.
6. **Backup expiry:** keep the closure tombstone/restore denylist until all relevant backups have expired and restore tests prove deleted accounts are not reintroduced.

#### Mandatory failure behavior

- If session revocation fails, stop before destructive work.
- If any local SQLite transaction fails, roll it back and leave the account restricted; do not report closure as complete.
- If PostgreSQL is enabled and its step fails after SQLite work, retain a durable pending state and retry idempotently; do not claim cross-database atomicity.
- If a retry encounters already-completed steps, it must not duplicate refunds, transfers, audit events, or deletions.
- Never log journal text, healing reflections, AI message bodies, PINs, recovery codes, passwords, payment secrets, or raw session tokens.
- The user-facing result must distinguish **access revoked**, **deletion processing**, **deletion verified**, and **backup expiry pending**.

**Approval status:** draft only. No retention durations, legal holds, report-retention exception, or closure grace period have been approved in this repository. Do not implement destructive behavior from this draft alone.


### Follow-up implementation boundary

The current source contains multiple schemas with different user-ID types and different cascade behavior. Before writing deletion code, the next engineering step is to map the actual runtime database wiring and enumerate every table from the active disposable staging schema, then reconcile those results with this inventory. No deletion service, schema migration, or destructive database operation was added in this follow-up.


## 2026-12-14 runtime wiring verification

A source-level runtime trace now distinguishes the three storage planes. This is based on the staging branch source and tests, not on opening any deployed database.

### Active legacy app account database

- `app.py` sets `DB_PATH` from `NEUROLENS_DB_PATH`, defaulting to `APP_DIR / "neurolens_data.db"`.
- `app.py` defines `get_local_db()`, enables SQLite foreign keys on each connection, calls `initialize_database()` during app startup, and uses this connection factory for the legacy account and private-data paths.
- `page_private_ask_ayna()` passes `get_local_db` into `SqlitePrivateAskAynaStore`; its two private-chat tables therefore belong to this legacy SQLite database, not the Phase 1 `modules/storage.py` database.
- `docs/ACCOUNT_INTEGRATION_PLAN.md` and `tests/test_storage_boundary_contract.py` explicitly keep the Phase 1 account module isolated from the existing app account flow.

### Isolated Phase 1 SQLite module

- `modules/storage.py` reads `NEUROLENS_DB` (default `neurolens.sqlite3`) and opens its own SQLite connection.
- The inspected `app.py` does not import or call `modules.storage`; its integer-keyed user schema is separate from the legacy app's text-keyed account schema.
- Its declared cascades do not protect or delete records in the legacy app database. It must not be treated as a second live account database without an explicit future integration.

### Staging PostgreSQL NeuroSocial route

- `app.py` defines `page_neurosocial()` and lazily imports `render_staging_neurosocial` when the NeuroSocial page is invoked.
- `modules/postgres_neurosocial_runtime.py` calls `staging_database_connection()` only after the explicit `NEUROLENS_ENABLE_POSTGRES_NEUROSOCIAL=1` flag and authenticated-session checks.
- `modules/staging_database_config.py` requires `NEUROLENS_ENV=staging` and an explicit `NEUROLENS_STAGING_DATABASE_URL`; it rejects production-like identifiers and does not fall back to the legacy SQLite path or Phase 1 `NEUROLENS_DB`.
- Therefore the PostgreSQL route is connected in application code but remains disabled by default and is not the primary account/authentication database. No hosted PostgreSQL connection was opened during this audit.

### Closure architecture consequence

The first account-closure implementation, if later approved, must treat the legacy `app.py` SQLite database as the primary account/authentication source. It must not delete from the isolated Phase 1 database merely because its schema contains a `users` table. If NeuroSocial PostgreSQL is enabled in a real staging deployment, its related identity links, social records, moderation evidence, and game records need a separately coordinated disposition step with idempotent retry and explicit audit retention. A single SQLite transaction cannot make the PostgreSQL and SQLite changes atomic.


### Disposable legacy SQLite startup-schema verification

On 2026-12-14, the staging test suite executed the actual legacy initializer function bodies against a newly created temporary SQLite database. The fixture used no deployed path, hosted credentials, or real account records.

The test invokes:

- `initialize_database()`
- `initialize_private_journal()`
- `initialize_appointment_table()`
- `initialize_staff_tables()`
- `initialize_extension_registry()`

It confirms that these initializers create the expected 19 distinct legacy tables, checks the declared foreign-key counts and their `NO ACTION` delete behavior, and verifies the appointment extension columns. The separate Private Ask Ayna store test continues to verify its two additional table definitions and lack of cascade declarations; those tables are initialized through the authenticated Private Ask Ayna storage adapter.

CI run #1478 completed successfully on commit `887e81a5eeb991aad530393f693ce080612525a2`: 1,038 tests passed. This establishes the schema created by the inspected initializer code in an isolated fixture. It does not prove that the hosted `NEUROLENS_DB_PATH` database has exactly this schema, that optional modules have been initialized in the hosted process, or that any live data has been reconciled.


### Remaining verification boundary

- The actual value of `NEUROLENS_DB_PATH`, the deployed SQLite file, its current table contents, and foreign-key state in the hosted process were not inspected.
- The actual staging PostgreSQL URL, project identity, migration state, and hosted data were not inspected or connected.
- Runtime wiring is source-verified; live environment wiring and disposable deployed-schema reconciliation remain pending.
- No user data, database, migration, account status, or deployment was changed.
