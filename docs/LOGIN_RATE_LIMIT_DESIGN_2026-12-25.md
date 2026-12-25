# NeuroLens login rate-limiting design review — 25 December 2026

## Status

**Design review only. No login limiter or production configuration was changed.** The deployment's storage durability, instance count, and trusted proxy boundary have not been verified.

## Confirmed application path

- The active Streamlit entry point is `app.py`; its account login calls the local `authenticate_user()` helper.
- The primary account database path is `APP_DIR / "neurolens_data.db"`.
- The login helper rejects invalid input lengths, uses PBKDF2-HMAC-SHA256 with 310,000 iterations, and performs a dummy verification for unknown or ambiguous identifiers.
- No persistent failed-login counter, cooldown, or account-login rate-limit helper was found in the active `app.py` path. Other lockout code in the file is for the private-vault feature, not account login.
- Supabase credentials are read and a client is initialized, but the inspected `app.py` contains no `supabase.*` data/auth calls. This does not establish a Supabase-backed rate limiter.
- `modules/auth.py` and `modules/security.py` are separate legacy modules and are not imported by the inspected `app.py` entry point. Their authentication/PIN behavior must not be confused with the active account-login flow.
- `.streamlit/config.toml` currently sets the upload-size limit only; no Streamlit OIDC configuration is present in that file.

## Risk

Repeated login attempts can repeatedly trigger expensive PBKDF2 verification. The active login path has no durable throttling control. Per-session counters would be bypassable by creating new sessions; process-memory counters would not coordinate across app instances or survive restarts.

A simplistic permanent account lockout is also unsafe: an attacker could intentionally lock out a legitimate account.

## Recommended architecture — pending deployment verification

1. **Edge protection:** configure a rate limit or managed challenge at the hosting edge/WAF for login traffic. Use client-IP data only when the hosting proxy boundary and header provenance are documented. Never trust arbitrary client-supplied `X-Forwarded-For` values.
2. **Shared application limiter:** use a durable, shared store with an atomic increment/expiry operation. A candidate is a dedicated Supabase/Postgres RPC or a managed Redis service, but neither is currently implemented or verified for this purpose.
3. **Privacy-preserving identity key:** derive a keyed HMAC of the normalized username/email using a dedicated server secret. Do not store raw passwords or raw login identifiers in the throttle table.
4. **Progressive delay:** apply short bounded delays/cooldowns to repeated failures, with decay/expiry. Avoid indefinite account lockouts and keep failure responses generic.
5. **Layered signals:** combine identity-based throttling with edge/IP-level throttling and monitoring. Do not use an account-only threshold as the sole control.
6. **Fail-safe behavior:** define how login behaves if the shared limiter is unavailable. The production policy must not silently fall back to an uncoordinated in-memory counter.

## Decisions required before implementation

- Confirm the exact production host and whether the primary SQLite file persists across restart, redeploy, and scale events.
- Confirm whether the app can run more than one replica/process against the same database.
- Identify the trusted reverse proxy / edge provider and its documented client-IP mechanism.
- Decide whether a managed shared store is available and who owns its credentials, access policies, backups, and monitoring.
- Approve bounded thresholds, cooldowns, retention, and support/recovery behavior.

## Verification plan after design approval

- Unit-test atomic increments, expiry, decay, concurrent attempts, and store errors.
- Integration-test multiple sessions and multiple app workers against the same shared store.
- Verify that raw identifiers, passwords, and proxy headers are not written to logs.
- Test legitimate users behind shared NATs and ensure one user cannot permanently lock another out.
- Confirm operational alerts for sustained failures and limiter outages.

## External guidance

OWASP recommends rate limiting authentication flows and warns that in-memory limits do not coordinate across multiple application instances. Streamlit documents OpenID Connect support through `st.login()`, `st.user`, and `st.logout()`; adopting an identity provider is a separate architecture decision, not a drop-in change to the current local-account database.

## Pillow advisory follow-up — 25 December 2026

- Pillow upstream merged PR #10641 (commit `f1d7ae17507a9131ee5f7599dd045a6ef4d40e08`) to guard ImageMath integer division and modulo against the `INT32_MIN / -1` overflow.
- The GitHub-reviewed advisory still lists **no patched release version**. PyPI's release history currently lists 13.0.0 as the latest release, so the merged source commit is not yet an installable fixed PyPI release for this project's ordinary dependency installation.
- Some secondary tracker descriptions mention a 13.1.0 boundary, but their package status tables still report the distribution as unfixed. This conflicts with the GitHub advisory's explicit "Patched versions: None" and the currently published PyPI release history. Do not treat 13.1.0 as an available or verified fixed PyPI package based on that wording alone.
- CI run #666 on commit `140d6ffc`: Python unit tests passed; dependency audit failed because the resolver installed Pillow 13.0.0 and pip-audit reported CVE-2026-137940 with no fix version.
- CI run #667 on commit `22807685`: **548 Python unit tests passed** (`Ran 548 tests ... OK`); dependency audit again failed on Pillow 13.0.0 / CVE-2026-137940.
- The active Photo Studio path was previously reviewed and no ImageMath use was found. This narrows the known trigger path but does not make the vulnerable dependency fixed or justify suppressing the audit.
- **Decision:** do not guess a version floor, install an unverified VCS build, or add an advisory ignore. Recheck PyPI and the upstream advisory when a release is published, then pin a verified fixed version and rerun the complete CI workflow.

## Release boundary

This review is based on source inspection, not the live host, deployed SQLite file, proxy configuration, or production traffic. No rate limiter was deployed, no production database was changed, and no deployment or merge was performed.


## Ayna conversation ownership follow-up — 25 December 2026

### Active schema and runtime

- The active `app.py` schema creates `ai_conversations` with `id` primary key and `user_id` NOT NULL, but does not declare a foreign key from `user_id` to `users(id)`.
- `ai_messages` has separate foreign keys from `conversation_id` to `ai_conversations(id)` and from `user_id` to `users(id)`. These constraints do not enforce that the message owner equals the conversation owner.
- `modules/sqlite_config.py` enables SQLite foreign-key enforcement on configured connections. This activates declared constraints, but cannot enforce the missing composite owner relationship.
- The runtime helpers add application-level safeguards: `ayna_user_owns_conversation()` checks both conversation ID and user ID; `ayna_save_message()` checks ownership and inserts with `INSERT ... SELECT` from the matching owner-scoped conversation. The history query also joins messages to conversations and filters on the conversation owner.
- The Ayna UI warns that chat history is stored as readable text and is not encrypted at rest.

### Existing safeguards and migration prototype

- Existing tests cover owner-scoped reads/writes, session conversation revalidation, authenticated user propagation, and SQLite integration behavior.
- `modules/ayna_schema_migration.py` is a read-only preflight. It counts orphaned conversation users, orphaned message conversations/users, and message/conversation owner mismatches. It does not change schema or data.
- `tests/test_ayna_composite_owner_constraint.py` proves in disposable SQLite that a composite foreign key can reject a cross-owner message.
- `tests/test_ayna_sqlite_rebuild_prototype.py` exercises a disposable-only table rebuild, including preservation of inbound foreign keys, indexes, triggers, views, rollback behavior, and SQLite pragma state. It explicitly does not provide a production migration entry point.
- These tests/prototypes are not evidence that the deployed database has been preflighted or migrated.

### Finding and next safe step

The active schema has a **database-level ownership-integrity gap**, although current runtime write/read helpers enforce owner scoping. A future migration would need a verified backup, read-only preflight against a copy of the actual database, review of every dependent schema object, an approved maintenance/rollback plan, and post-migration `PRAGMA foreign_key_check`. Do not run the test prototype against production or automatically repair mismatched rows: any legacy mismatch requires an explicit data-retention/ownership decision.

No production schema or data was changed during this review.


## Account deletion and Ayna retention interaction — 25 December 2026

### Main-app deletion request path

- The active main-app request module is `modules/main_account_deletion.py`, imported by `app.py`. It records/cancels requests and records an administrative retention-review acknowledgement only; it contains no deletion executor.
- `main_account_deletion_requests.user_id` references `users(id)` with `ON DELETE CASCADE`. A trigger blocks deleting a user while that user's request is Pending. A Cancelled request can cascade away if a separate, authorized deletion process later deletes the user.
- `main_account_deletion_audit` deliberately has no user foreign key and has triggers preventing update/delete. This allows minimal request/audit history to remain if the subject account is eventually deleted.
- `main_account_deletion_reviews` is also intentionally not user-FK-cascaded in the current code. It records the review outcome as exactly "Retention review required; deletion not approved"; it does not authorize deletion.
- The request UI explicitly tells users that request submission does not immediately erase account, recovery, appointment, financial, backup, or provider data.

### Ayna conversation retention implications

- `ai_conversations.user_id` currently has no declared foreign key to `users(id)`.
- `ai_messages.user_id` and `ai_messages.conversation_id` each have foreign keys, but neither uses `ON DELETE CASCADE`. With foreign-key enforcement enabled, remaining message rows can prevent deletion of the corresponding user and/or conversation.
- Therefore, simply deleting a user row is not a complete Ayna history-erasure workflow. It may be rejected by SQLite while messages remain; if messages were removed independently, conversation rows could remain orphaned because their user owner is not constrained.
- No active `DELETE FROM users` executor was found in the inspected repository search. The active request/review module does not perform deletion. This is a source review, not proof about external operators, backups, exports, or provider copies.
- The legacy `modules/account_deletion.py` uses a separate integer user-ID contract and a different `account_deletion_requests` table. It must not be treated as the active main-app deletion path without confirming its call sites and database compatibility.

### Safe deletion design prerequisites

Before any account-deletion executor is introduced, define a retention matrix for each account-linked dataset, including Ayna conversations/messages, private journal, recovery data, appointments, payment/financial records, audit events, exports, backups, and third-party/provider data. For each dataset, specify whether it is deleted, retained, anonymized, or held under a documented legal/operational requirement, who authorizes that outcome, and how it is verified.

For Ayna history specifically, decide whether account deletion must erase chat content, retain a minimal legal/security record, or support a user export before deletion. Then implement a single transactional workflow with explicit ordering, idempotency, backup/rollback strategy, and tests against a copy of a representative database. Do not delete chat rows or change cascade behavior based only on the existence of a deletion request.

### Review outcome

Current controls are **request intake and retention-review acknowledgement**, not account erasure. Ayna data deletion behavior is not yet defined as an approved policy. No user data, schema, or production database was changed during this review.


## Account export scope and deletion-readiness follow-up — 25 December 2026

### Export behavior confirmed

- The profile/account screen calls `build_main_account_export(str(user["id"]), get_local_db)` and catches `ValueError` / `sqlite3.Error` with a generic UI message.
- The export starts a SQLite read transaction, fetches the account row by ID, and reads each allowlisted table using a `user_id = ?` filter. It serializes the result before committing and closes the connection.
- The allowlist includes account profile fields (excluding password hash/salt), settings, Ayna conversations/messages, AI usage, challenge results, encrypted journal entries, research bookmarks, appointment requests, audit logs, and the main deletion-request row.
- Ayna message `content` is included as readable text. Journal `encrypted_content` is included as stored ciphertext; the export does not decrypt it.
- Tests verify user-A export does not include user-B records and does not expose password hashes/salts. They also explicitly verify that recovery check-ins/goals, eBook chapters, and journal-vault key/PIN material are not included.

### Scope limitations and interpretation

- This is an allowlisted **main-database export**, not a full account archive or deletion manifest. Feature tables excluded by design may still contain account-related records.
- The export notice and profile UI disclose that separate modules/providers may hold more data; however, the downloadable file does not enumerate every excluded dataset or explain that Ayna chat content is readable.
- Deletion-request audit and review tables are not in the export allowlist. The main deletion request row is included, but audit/review history may not be.
- The active schema contains other feature tables, including `journal_vault`, `journal_vault_attempts`, and `ebook_chapters`; these are deliberately excluded by the current export tests. Do not add PIN hashes, wrapped keys, or other credential/key material to a user export.
- The app source contains more than one `appointment_requests` table declaration with different column/type shapes in separate initialization paths. The export safely intersects the allowlist with actual table columns, but this can silently omit unavailable fields and does not resolve which legacy schema is authoritative. Confirm the deployed schema and migration history before promising exact appointment export coverage.

### Deletion-readiness outcome

An export request can be fulfilled for the documented allowlist, but the current export cannot be treated as proof that all account-linked data has been enumerated, exported, or erased. Before any deletion executor is approved:
1. Publish a user-readable export manifest listing included and excluded datasets and the treatment of readable chat vs encrypted journal/eBook data.
2. Reconcile duplicate/legacy table declarations and validate the live schema on a database copy.
3. Decide whether deletion audit/review history is retained, minimized, or otherwise handled under the approved retention policy.
4. Build an explicit per-dataset deletion/retention checklist and verify it against the export manifest, backups, and provider-held copies.

No export behavior, production data, schema, or deletion behavior was changed during this review.


## Deletion review-record integrity check — 25 December 2026

- The deletion test suite verifies append-only protection for `main_account_deletion_audit`: direct UPDATE and DELETE attempts raise SQLite integrity errors. It also verifies that audit insertion failure rolls back the corresponding cancellation status change.
- The review table `main_account_deletion_reviews` is created with a unique `request_id` and a CHECK-constrained outcome, but the inspected module does not create UPDATE/DELETE prevention triggers for that table.
- The tests verify that an acknowledgement is recorded once, is tied to a pending request, requires an active configured owner, and does not approve deletion. They do **not** verify that an existing review row cannot later be modified or deleted directly.
- This is a narrower integrity gap than the append-only audit stream: the audit event records that an acknowledgement occurred, but the review table's current outcome/reviewer metadata is not itself protected against direct database edits by the same trigger pattern.
- Recommended next step: decide whether the review table is intended to be immutable evidence or merely a current-state convenience record. If immutable, add matching BEFORE UPDATE and BEFORE DELETE triggers plus tests for both; retain the audit stream as the event history. If mutable by policy, document authorized correction/override semantics and emit a separate append-only correction event rather than silently rewriting history.
- No code/schema change was made for this observation; no deletion or production data action was performed.


## Recovery Space database and export boundary — 25 December 2026

### Confirmed module behavior

- `modules/recovery_space.py` creates `recovery_checkins` and `recovery_goals`, each with a `user_id` foreign key to `users(id)` using `ON DELETE CASCADE`.
- Its connection helper accepts an optional connection factory. When one is supplied, it enables SQLite foreign-key enforcement on that connection. When omitted, it uses `modules.storage.get_connection()`.
- `modules/storage.py` defines a separate default database path, `NEUROLENS_DB` (default `neurolens.sqlite3`), and its legacy `users` table uses an integer autoincrement primary key. This differs from the inspected main-app account schema, which uses string account IDs and a separate database path.
- `modules/recovery_data_export.py` provides a separate Recovery Space JSON export. It serializes only explicit fields from already user-scoped check-ins and goals and warns that the file is unencrypted.
- The main account export allowlist does not include `recovery_checkins` or `recovery_goals`. The existence of a separate Recovery Space export does not establish that both exports use the same database or the same account identity namespace.

### Deletion and export implication

Do not assume that deleting a main-app `users` row will cascade-delete Recovery Space records. That depends on which database/connection factory the deployed Recovery Space path actually uses and whether its user IDs map to the main-app account IDs. Conversely, do not merge the legacy integer-ID schema into the main-app string-ID deletion plan without verifying the live wiring and data mapping.

### Required verification before any deletion workflow

1. Trace every active Recovery Space call site and record whether it passes the main-app connection factory or uses the module's legacy default.
2. Inspect the deployed database paths and actual `users` key types on read-only copies; do not infer from source declarations alone.
3. Verify account identity mapping across the two stores, if both are active.
4. Decide whether Recovery Space export remains a separate user action or becomes part of a consolidated archive; avoid silently omitting the separate export.
5. Test cascade behavior only on disposable copies with foreign keys enabled, and confirm the actual deployment connection configuration.

This finding adds a separate-store verification dependency to the deletion-readiness checklist. It does not prove that the deployed app currently has two active user stores, and no database, code behavior, or user data was changed.


## Recovery Space active wiring traced — 25 December 2026

The active Streamlit route is now traced in source:

- `app.py` imports `render_recovery_space` from `modules.recovery_space`.
- `page_recovery_space()` first calls `require_login()`, then calls `render_recovery_space(current_user(), connection_factory=get_local_db)`.
- `get_local_db()` opens `APP_DIR / "neurolens_data.db"` and applies `configure_sqlite_connection`.
- The main-app `users` table in that same database declares `id TEXT PRIMARY KEY`.
- `modules.recovery_space._connection()` uses the supplied factory when present, enables `PRAGMA foreign_keys = ON`, and closes the connection. Therefore the active Recovery Space route uses the main-app database and main-app string user IDs; the legacy `modules.storage.get_connection()` / `NEUROLENS_DB` path is only the fallback when no factory is supplied.
- Active Recovery Space initialization creates `recovery_checkins` and `recovery_goals` with `FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE`.

### Updated conclusion

For the traced active Streamlit route, Recovery Space data is in the main-app database and its declared foreign keys are configured to cascade when a user row is deleted. This resolves the earlier uncertainty about the active route's database selection. It does **not** prove that a deployed database has those exact constraints: `CREATE TABLE IF NOT EXISTS` does not retrofit an existing table, and the live schema has not been inspected. Also, the account export still omits Recovery Space tables, while the Recovery Space screen provides its own separate unencrypted JSON export.

### Remaining verification

- On a read-only copy of the deployed database, inspect `PRAGMA foreign_key_list(recovery_checkins)`, `PRAGMA foreign_key_list(recovery_goals)`, and `PRAGMA foreign_keys` on the actual connection.
- On a disposable database only, test that deleting a user cascades to both Recovery Space tables and that pending deletion-request triggers/foreign keys behave as intended.
- Confirm whether users are told clearly that Recovery Space requires its separate export download; do not describe the main account export as a complete archive.

No live database was accessed or modified. No deletion was executed.


## Recovery Space export discoverability — 25 December 2026

- The main account export is generated by `build_main_account_export(..., get_local_db)` and its allowlist deliberately excludes `recovery_checkins` and `recovery_goals`.
- Recovery Space separately offers a JSON export containing the signed-in user's structured check-ins and goals. The screen already warns that this JSON is readable and unencrypted.
- Before this change, the main account export caption said that separate modules may hold additional data but did not name Recovery Space or direct the user to its separate export action. The account export caption now explicitly says Recovery Space check-ins and goals are excluded and must be downloaded separately from the Recovery Space page.
- Existing tests cover account isolation, secret exclusion, and deliberate omission of Recovery Space tables from the main export; `tests/test_recovery_space_privacy.py` also tests cascade deletion on an isolated in-memory SQLite database. These tests do not inspect or prove the live deployed database schema.
- No export contents, schema, account data, or deletion behavior was changed. The change is limited to making the existing export boundary more discoverable in the account UI.


## Deletion review acknowledgement integrity follow-up — 25 December 2026

- The review acknowledgement row is intended to record that the configured owner reviewed retention requirements; it is not a mutable approval state and does not authorize deletion.
- Added SQLite BEFORE UPDATE and BEFORE DELETE triggers for `main_account_deletion_reviews`, created alongside the review table in both active creation paths. Existing rows are protected when the code next ensures the table and triggers.
- Added a test that creates a valid acknowledgement, verifies direct UPDATE and DELETE attempts fail, and confirms the original reviewer and non-approval outcome remain unchanged.
- This protects against ordinary SQL-level mutation through the configured SQLite connection. It is not tamper-proof against an administrator who can alter/drop the database triggers or replace the database file; operational access controls and backup retention remain separate requirements.
- Corrections should be represented by a separate, authorized append-only correction event rather than rewriting the acknowledgement. No such correction workflow is implemented.
- No deletion executor, account data erasure, production database change, merge, or deployment was performed.


## Appointment and billing retention dependencies — 25 December 2026

This is a source-level schema review only. It does not establish the deployed database's actual schema or data. No deletion workflow was executed.

### Confirmed schema relationships

| Dataset | Current relationship / deletion implication |
|---|---|
| `secure_appointment_requests` | Patient and professional each reference `users(id) ON DELETE CASCADE`. Deleting either party can delete the appointment row. |
| `professional_weekly_availability` | Professional FK cascades on account deletion. |
| `appointment_status_history` | Stores request ID and actor ID as plain text; no FK to appointment or user. Rows may remain after appointment/account deletion. |
| `appointment_notifications` | Recipient/request IDs and message are plain text; no FK. Notifications may remain and become orphaned after account/appointment deletion. |
| `consultation_invoices` | Patient and professional FKs cascade; appointment FK also cascades. Invoice rows may disappear when a related account or appointment is deleted. |
| `payment_transactions` | Stores object type/ID without an FK to invoice or account-fee intent. Transactions can remain after the referenced business object disappears. |
| `payment_ledger_entries` | FK to payment transaction, no cascade clause; retained entries can prevent deleting a referenced transaction. |
| `processed_provider_refunds` | FK to payment transaction, no cascade clause; refund records can also prevent deleting a referenced transaction. |
| `payment_refund_requests` | User FK cascades on account deletion. |
| `payment_refund_review_audit` | FK to refund request has no cascade clause. Existing review-audit rows can block deletion of a refund request, and therefore block deletion of the user through the refund-request cascade. |
| `account_fee_intents` | User FK cascades; a corresponding payment transaction has no declared FK to the intent. |
| `recovery_sponsorship_requests` | User FK cascades. |
| `sponsorship_review_audit` | Request FK cascades, so review history is deleted along with its sponsorship request. |
| `account_fee_settings_audit` | Actor ID/email are plain text, no user FK; audit rows can remain after the actor account is deleted. |

### Deletion implications and policy decisions

1. **Do not interpret a successful user-row deletion as complete erasure.** Appointment notifications/history and account-fee audit records may remain because they are not connected by foreign keys. Payment transactions/provider events may also remain with object IDs that no longer resolve.
2. **Do not delete billing rows by cascading them blindly.** Payment transactions, ledger entries, refund processing references, and provider event records may be required for reconciliation, chargeback handling, financial records, or legal retention. The appropriate retention period and permitted minimization must be approved by the product owner and relevant finance/legal advisers.
3. **Refund audit creates a hard dependency.** The refund-request row is configured to cascade from the user, but its review-audit child has a restrictive FK. A user deletion with an audited refund request can fail under SQLite foreign-key enforcement. This is a concrete reason a deletion executor needs a preflight dependency report and an explicit retention strategy.
4. **Appointment history and notifications need a documented outcome.** Decide whether to erase, anonymize, or retain them for the other appointment participant, and whether message text contains personal information that needs minimization.
5. **Sponsorship audit currently follows the request's deletion.** If audit retention is required, the current cascade may be too aggressive; if privacy erasure takes priority, document that behavior and verify backups/provider copies separately.
6. **Payment event tables need reconciliation rules.** Their lack of user FKs means they will not automatically disappear with a user. Map each event to the underlying invoice/intent and decide whether to retain financial evidence while removing direct identifiers.

### Safe next step

Before designing an executor, create a copy of the deployed database and run a read-only dependency inventory for the target user across all of these tables, including FK checks and orphan detection. The resulting per-user manifest should classify each row as delete, retain, anonymize, or manual/legal review, with a named authorization and verification method. Do not change the current FK actions or delete audit/financial rows until that policy is approved.

No runtime behavior, schema, account data, payment records, or appointment records were changed during this review.


## Read-only account deletion dependency inventory — 25 December 2026

Added `modules/account_deletion_preflight.py` and focused unit tests.

- The helper verifies that the requested account exists, then inspects ordinary SQLite table metadata and counts rows in columns named `user_id` or ending in `_user_id`.
- It returns table names, reference-column names, counts, and a fixed `manual_review_required` classification. It does not return row contents, messages, emails, payment references, or the account identifier.
- It runs SELECT statements and schema PRAGMAs only; it does not modify rows or schema.
- The result explicitly sets `complete_erasure_assessment` to false. It is a first-pass direct-reference inventory, not a deletion plan.
- It does not discover indirect child rows that lack a direct account-reference column, provider-held data, backups, exports, logs, or schema drift in a deployed database. Counts are not a transactionally frozen snapshot unless the caller supplies a stable read-only snapshot.
- The helper is not wired into the account UI or deletion workflow. It must first be tested against a disposable copy of the actual deployed schema, with additional relationship-specific checks for invoice/refund child records and foreign-key blockers.
- Every reported row remains manual-review-only. No automatic deletion, anonymization, account status change, or production database access is performed.

The helper and tests are committed on the recovery development branch. CI is required before treating the implementation as verified.


### Foreign-key relationship inventory extension

The read-only helper also returns SQLite foreign-key edges for every ordinary table: child table/column, parent table/column, and the declared `ON DELETE` action. It counts one-hop child rows when the parent table has a direct `user_id` or `*_user_id` reference matching the account. For example, ledger entries linked to a directly account-referenced payment transaction are counted without returning transaction or ledger contents. This is not a recursive traversal: multi-hop descendants, views, virtual tables, external systems, and actual cascade/restrict effects are not fully assessed. Composite foreign-key groups and implicit parent-key mappings are deliberately excluded from indirect row counts rather than approximated as independent column matches. A disposable-database deletion simulation and manual finance/legal review remain required before any executor is considered.
