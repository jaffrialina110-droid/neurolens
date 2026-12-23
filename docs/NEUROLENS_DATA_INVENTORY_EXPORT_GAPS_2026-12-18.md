# NeuroLens Data Inventory and Account Export Gaps

**Date:** 2026-12-18  
**Status:** Engineering inventory draft; not a legal retention policy or authorization to export every listed field.  
**Branch:** `recovery-platform-development`

## Scope and method

Reviewed the current `app.py` database setup, account export allowlist, and the feature-module schemas and page wiring on this branch. The main app's `get_local_db()` opens `neurolens_data.db`. The Recovery Space, Professional Portal, Consent Centre, Secure Appointments, Consultation Billing, Account Billing, and Payment History pages pass that same factory into their modules. Therefore, these feature tables are created in the main app database when their initialization paths run; they are not automatically separate databases in the current page wiring.

`modules/storage.py` separately defines a legacy `NEUROLENS_DB` / `neurolens.sqlite3` store. Recovery Space can use that fallback only when no connection factory is supplied. The current main-app route supplies `get_local_db`, so that fallback is not the route used by the reviewed page. Other older modules may still use the legacy store; it needs a separate runtime/deployment check before any complete-export claim.

The app initializes a Supabase client when credentials are configured. No direct `supabase.` data operations were found in the reviewed `app.py`; this does not establish that no external provider or hosting service stores user data.

## Inventory and export coverage

| Store / table | Account relationship | Sensitivity | Current JSON export | Safe next step |
|---|---|---|---|---|
| `users` | Exact `users.id` | Identity/account | Included allowlisted profile fields only | Keep password hash/salt excluded. |
| `user_settings` | `user_id` | Preferences | Included | Existing user filter is appropriate. |
| `ai_conversations`, `ai_messages` | `user_id` | Private AI content | Included | Preserve exact account scoping; review message retention separately. |
| `ai_usage_daily`, `ai_usage_reservations` | `user_id` | AI usage and quota metadata | Added to account export on 2026-12-23; user-scoped fields only | Export usage date, request count, reservation status and creation time; omit internal reservation IDs. Define a retention period before adding cleanup. |
| `challenge_results` | `user_id` | Personal activity/self-report | Included | Keep clear that scores are not clinical measurements. |
| `journal_entries` | `user_id` | Private journal | Included as stored ciphertext | Do not describe ciphertext as readable journal content. |
| `research_bookmarks` | `user_id` | Personal research activity | Included | Existing user filter is appropriate. |
| `appointment_requests` (legacy/main app) | `user_id` | Contact/appointment intent | Included | Keep distinct from secure professional appointment workflow. |
| `audit_logs` | `user_id` (nullable) | Security/activity metadata | Included for exact user ID | Do not export global/null-user logs. |
| `main_account_deletion_requests` | `user_id` | Account lifecycle | Included | Existing request status is not proof of deletion. |
| `main_account_deletion_reviews` | Linked through request ID; reviewer is owner | Administrative review evidence | Not included | Do not expose reviewer email in account export. If needed, include only the user's request outcome/timestamp through a controlled join. |
| `recovery_checkins` | `user_id` | Highly sensitive recovery self-report | Not included | Candidate for user-only export after explicit product/privacy review; include only the requesting user's own rows. |
| `recovery_goals` | `user_id` | Sensitive recovery goals | Not included | Candidate for user-only export after review. |
| `professional_applications` | `user_id` | Professional identity/qualifications | Not included | Export only to the applicant; review notes may contain administrative content and need field-level policy. |
| `professional_review_audit` | `application_id`; owner reviewer identity | Administrative/credential review | Not included | Do not export owner identity/email or internal review evidence by default. Decide whether a limited applicant-visible status history is appropriate. |
| `patient_professional_consents` | Patient and professional IDs | Sensitive permission/relationship metadata | Not included | Design separate patient-side and professional-side views; redact the other party's personal data. |
| `patient_consent_audit` | Linked by `consent_id`; actor ID | Sensitive consent history | Not included | Export only the requesting user's own consent events with role-aware redaction. |
| `secure_appointment_requests` | Patient and professional IDs | Sensitive appointment coordination and notes | Not included | Include only records where requester is a participant; redact the counterparty's identifying fields and assess scheduling-note content. |
| `professional_weekly_availability` | `professional_user_id` | Professional schedule | Not included | Applicant/professional-only export; not relevant to patient export. |
| `appointment_status_history` | Linked by `request_id`; actor ID | Appointment audit trail | Not included | Join through an appointment where requester is a participant; redact counterparty identifiers. |
| `appointment_notifications` | `recipient_user_id` | Private notifications | Not included | Candidate for recipient-only export; verify no message text discloses third-party data. |
| `professional_consultation_pricing` | `professional_user_id` | Professional commercial settings | Not included | Export only to that professional. |
| `consultation_invoices` | Patient and professional IDs | Financial/appointment records | Not included | Role-specific export; redact counterparty identity and retain amounts/status needed by that account. |
| `platform_fee_settings` | Global configuration | Platform operations | Not included | Never include in an individual account export. |
| `account_fee_intents` | `user_id` | Account billing | Not included | Candidate for user-only export; avoid exposing platform configuration. |
| `recovery_sponsorship_requests` | `user_id` | Sensitive financial/access request | Not included | Candidate for user-only export; review reason category and status. |
| `sponsorship_review_audit` | Linked by request; owner actor | Administrative/financial review | Not included | Do not expose owner email or internal review details by default. |
| `payment_refund_requests` | `user_id` | Financial/refund request | Not included | Candidate for user-only export; keep refund reason/status scoped to requester. |
| `payment_provider_events` | Global event; object reference | Payment-provider metadata | Not included | Do not export globally. If user-visible payment history is required, join via that user's own invoice/fee intent and select minimal fields. |
| `payment_transactions` | Global object reference | Financial transaction metadata | Not included | Same: resolve ownership through invoice/fee intent; never dump the global table. |
| `payment_ledger_entries` | Linked by transaction ID | Financial ledger | Not included | Include only entries for a transaction proven to belong to the requesting account; review accounting obligations. |
| `processed_provider_refunds` | Linked to transaction | Provider reconciliation | Not included | Internal reconciliation record; exclude from user export unless a reviewed user-facing subset is defined. |
| `journal_vault` | `user_id` | PIN/recovery hashes and wrapped encryption keys | Not included | Correctly exclude secrets and key-wrapping material. Never export these fields as ordinary account data. |
| `ebook_chapters` | `user_id` | Private encrypted personal writing | Not included | A clear export gap. Design a secure user-decrypted export while the private session is unlocked; do not expose vault keys or PIN/recovery hashes. Ciphertext-only export is possible but may be unusable without the key lifecycle. |
| Legacy `modules/storage.py` tables | Integer IDs in separate `NEUROLENS_DB` store | Mixed personal/social data | Not included | Verify whether any live feature still writes there. Do not merge integer-ID records into text-ID main account export without an explicit identity mapping and isolation tests. |
| Supabase / external providers / hosting backups | Deployment-dependent | Potentially sensitive | Not covered | Inventory actual configured services, objects, logs, backups and provider retention/deletion controls before claiming complete export or deletion. |

## Key findings

1. **The export is not a complete NeuroLens account export.** Its own notice correctly limits scope, but it omits recovery, professional, consent, secure appointment, billing, refund, and encrypted ebook data.
2. **Several feature modules share the main app database in current page wiring.** Their omission is an allowlist/coverage gap, not evidence that they live in a separate database.
3. **Some tables are intentionally global or contain another person's information.** They must not be added with a broad table dump. Ownership must be proven by a user-scoped relationship, and counterparties' personal information must be minimized or redacted.
4. **Private vault secrets must remain excluded.** `journal_vault` contains PIN/recovery hashes and wrapped-key material. Those are authentication/key-management secrets, not exportable profile data.
5. **Encrypted ebook chapters are user-owned content but need a safe export design.** The app decrypts them only during an active private session using the in-session master key. A future export should use that existing unlock boundary and must not include key material.
6. **The legacy storage module is a deployment uncertainty.** The current Recovery Space route passes the main database factory, but the legacy fallback exists. Verify actual production configuration and any remaining callers before describing the data inventory as exhaustive.
7. **No complete retention/deletion promise follows from this inventory.** Payment records, consent evidence, appointment history, audit events, backups, and external services need approved purpose-specific retention rules.

## Recommended implementation order

1. Keep the current export boundary and its explicit scope notice; do not broaden it with unrestricted table iteration.
2. Add tests proving that recovery check-ins and goals are not currently included, and that user A cannot receive user B's data.
3. Design role-aware export sections for recovery records, professional application status, consent metadata, appointments/notifications, and invoices/refunds. For every section, define requester ownership, allowed columns, counterparty redaction, and empty/missing-table behavior first.
4. Design a private-session-gated readable ebook export. Keep `journal_vault` secrets excluded.
5. Resolve whether the legacy database or any external service contains live user records; record the evidence and its limits.
6. Update the retention matrix only after the complete store inventory and legal/accounting review. Do not implement a deletion executor from this draft alone.

## Verification limitations

This is a static source review of the named branch files and page wiring. It does not inspect a deployed database, production secrets, provider dashboards, hosting backups, or runtime traffic. No test suite or CI run is claimed by this document.


## Export coverage update — 2026-12-23

The main account export allowlist now includes the user's own `ai_usage_daily` and `ai_usage_reservations` records. Exported fields are limited to usage date, daily request count, reservation status, and creation timestamp; internal reservation IDs are intentionally omitted. Tests seed two accounts and verify that the requesting account's usage is included while the other account's usage is excluded.

This improves account export coverage for AI usage metadata. It does not define a retention period or authorize automatic cleanup of reservation history. Existing reservation rows remain subject to a future approved retention policy.


## Feature-specific export and counterparty review — 2026-12-23

### Recovery Space

The Recovery Space page has a separate, user-triggered JSON download. It calls `list_checkins_for_export(user_id, ...)` and `list_recovery_goals(user_id, ...)`, then passes those rows through `build_recovery_data_export`. The query functions filter by the requested `user_id`; the serializer applies explicit field allowlists and omits database IDs and account identifiers. The UI and payload both disclose that the downloaded JSON is readable and not encrypted. This is a feature-specific export, not part of the generic main-account export.

### Secure appointments

Secure appointment requests are intentionally not included in the generic account export. A request contains both patient and professional identifiers and scheduling notes; history and notifications are stored in separate tables. The professional-side request and calendar projections remove the patient's raw account ID before returning rows, but the patient-side `_patient_requests` query currently retains `professional_user_id` because the UI uses it for availability and replacement-professional workflows. That identifier is an internal application field and should not be described as absent from the returned patient-side data. Appointment history access is limited to the patient or the assigned verified professional. A future export must define separate patient/professional views, redact counterparty identifiers and notification content where appropriate, and preserve only the requester's own permitted history. Do not export the full request or history tables by a broad `user_id` query.

### Billing and payment ledger

Consultation invoices identify both patient and professional. Payment transactions, provider events, ledger entries, and processed refunds are linked through object/provider/transaction references and do not all carry a direct account owner. Refund requests do carry a user ID but also reference a shared invoice/payment object. No generic export of these ledger tables is implemented or recommended without a reviewed per-role projection. Any future invoice/refund export should verify the requesting party's relationship to the invoice, expose only their allowed fields, and avoid provider secrets, counterparty personal details, and internal reconciliation identifiers.

### Retention and deletion

These findings are static source observations, not a production database or legal-retention determination. No retention durations are approved. In particular, consent evidence, appointment/dispute history, invoices, provider events, ledger entries and refund records must not be automatically purged or cascade-deleted based only on an account-closure request.

### Account deletion and foreign-key cascade review — 2026-12-23

The main account deletion module is request intake and review acknowledgement only; it does not execute deletion. The request tables reference `users(id)` with `ON DELETE CASCADE`, while a trigger blocks deleting a user who still has a pending request. Recovery Space check-ins and goals also declare `ON DELETE CASCADE` to the user row. The payment ledger's `payment_refund_requests.user_id` likewise declares `ON DELETE CASCADE`, but `payment_refund_review_audit.refund_request_id` references the refund request without an `ON DELETE` action. With SQLite foreign-key enforcement enabled, an existing refund-review audit row can therefore block deletion of its parent refund request (and consequently block the user deletion); without such an audit row, the refund request may cascade away. By contrast, `payment_transactions`, `payment_provider_events`, `payment_ledger_entries` and `processed_provider_refunds` are not linked to the user row by a direct ownership foreign key, so they can remain after their invoice/fee-intent ownership record is deleted, leaving financial reconciliation records without the original account object. Secure appointment requests and consultation invoices also declare user/request cascades, while appointment history and notifications use request/account identifiers without declared foreign keys and may remain as orphaned records. The deletion-audit table is append-only but does not declare a foreign key to its request, so its history may also outlive the request row. These are conditional source-level behaviors, not evidence that production deletion currently occurs; actual effects depend on live schema state, foreign-key enforcement and existing child rows. Do not implement a user-row deletion executor or rely on cascades until a reviewed retention/legal policy defines per-table disposition, accounting evidence preservation, anonymization, backup handling and external-provider actions. Verify live database foreign-key settings and row relationships before any migration or deletion operation.


### Recovery Space deletion and storage controls — 2026-12-23

The Recovery Space module scopes check-in reads, exports, updates and deletes by the supplied account ID. Goal updates and deletes use both the goal ID and account ID in the SQL predicate, and the privacy tests cover cross-account deletion attempts. The Streamlit page obtains the account ID from its signed-in user object before rendering the module. These are positive source-level ownership controls; they do not replace a live authorization/runtime review.

Individual check-ins and goals are deleted with direct SQL DELETE statements. There is no soft-delete state, undo/restore workflow, deletion confirmation step, or Recovery Space-specific append-only audit event for these operations in the reviewed module. Successful operations commit through the module's connection context manager. A user can therefore remove an entry permanently through the current UI, but the system does not retain an in-feature record of who deleted which entry or when. Do not add sensitive content to audit logs; if deletion evidence is required, define a minimal event schema and retention policy first.

The structured recovery fields are stored as ordinary SQLite columns; the module does not encrypt these values at rest. The UI's wording “private Recovery Space” describes account scoping and non-sharing behavior, not cryptographic confidentiality. The JSON export is also readable and unencrypted, as the UI already discloses. Avoid describing these records as encrypted or as end-to-end private. A future encryption change requires key management, migration, export, recovery, and deletion design rather than a superficial UI label change.

The existing privacy tests verify account isolation and that a direct user-row deletion cascades only that account's recovery check-ins/goals in the test database. They do not establish production foreign-key settings, backup erasure, or a reviewed retention policy. No recovery data retention duration is currently approved.

### Appointment projection clarification — 2026-12-23

A follow-up code inspection corrected the earlier statement about counterparty IDs: `_patient_requests` includes `professional_user_id` in its returned row objects for internal UI workflows; `_professional_requests` and `list_professional_calendar` remove `patient_user_id` before returning their row objects. This is not an account-export inclusion and does not establish that the patient-facing UI visibly displays the professional's raw ID. The account export allowlist continues to omit secure appointment, history, and notification tables.


### Payment ledger integrity controls — 2026-12-23

The provider-neutral payment module processes signed provider events in a database transaction, checks event IDs for duplicate delivery, validates expected object/amount/currency, and records full-refund references with uniqueness constraints. Refund review status changes and their corresponding review-audit inserts are performed atomically; tests exercise rollback when the audit insert fails. These are positive source-level controls, not evidence of a live provider integration or production ledger reconciliation.

The reviewed schema does not define append-only UPDATE/DELETE protection triggers for `payment_provider_events`, `payment_transactions`, `payment_ledger_entries`, `processed_provider_refunds`, or `payment_refund_review_audit`. The reviewed module has no ordinary application path for editing/deleting the ledger entries, but the database schema itself does not prevent such mutations by another SQL path or privileged database operator. Treat this as an integrity-hardening gap for financial evidence, not proof that records have been altered. Before enabling real payments, define an audited correction/reversal model (rather than editing historical rows), restrict database write access, and add tests that verify the intended immutability controls. Do not add blanket triggers until migration, reconciliation, and administrative correction procedures are designed.

The owner refund-review guard compares the signed-in user email with the configured owner email, and review transitions record actor ID/email. This is application-level authorization; the current review is static and does not establish deployment-secret security, production account status validation, or provider-side authorization. The UI explicitly says approval does not issue a refund; only a later verified provider refund event changes transaction status. No live charge, webhook endpoint, provider refund API, payout, or production provider connection is implemented by this module.


### Main account export failure and isolation review — 2026-12-23

The export builder first verifies the requested account exists, selects a fixed allowlist of account columns, and scopes each included table query by the same supplied `user_id`. It checks table existence and intersects configured columns with the live table's declared columns, skipping tables without a `user_id` column. The main Account page passes the signed-in user's ID and catches `ValueError` and SQLite errors to show a generic failure message. The builder closes its connection in a `finally` block. These controls reduce accidental broad-table export and avoid exposing raw database errors in the UI.

The current focused tests verify two-account isolation for journal entries, AI messages, usage counters/reservations and audit logs; exclusion of password hashes/salts, Recovery Space tables, ebook chapters and vault key/PIN material; and rejection of empty or unknown account IDs. The test fixture does not yet exercise every allowlisted table, a table with a reduced/older column set, a table declared `WITHOUT ROWID`, or failures during connection/query/serialization. The implementation orders each record query by SQLite `rowid`, so a future allowlisted `WITHOUT ROWID` table would raise an SQLite error and the UI would show the generic export failure rather than produce a partial file. This is fail-closed for that case, but compatibility is not currently tested.

The export builder does not start an explicit read transaction spanning the account lookup and all table queries. Each SELECT is account-scoped, but concurrent updates during export could mean the JSON reflects slightly different database moments across sections. If a consistent point-in-time export becomes a product requirement, add a read transaction and tests for snapshot behavior. Do not broaden the allowlist or add recovery, billing, consent, appointment, or vault tables without a separate role-aware field review and account-isolation tests for each.


### Private eBook export and unlocked-session lifecycle — 2026-12-23

The Personal eBook page requires login, an existing vault, and an active private session before displaying chapters or export controls. The unlock helper clears any previous private session before a fresh attempt, verifies the account-scoped vault PIN, unwraps the master key, resets lockout bookkeeping, and requires a successful unlock audit event before placing the key in session state. Chapter loading is account-scoped by the current user ID and decrypts content only after the active-session check. The JSON serializer uses an explicit field allowlist and rejects malformed chapter records; it does not accept or handle key material. Logout/account-switch cleanup clears the private master key and account-scoped session data.

The JSON and PDF downloads contain readable plaintext, and the page explicitly warns users that these files are not encrypted. Once export bytes have been prepared and rendered to the browser, a later vault lock or idle timeout cannot recall a copy already delivered or saved by the browser. This is an inherent post-download boundary; the application must not claim that locking the vault erases downloaded files. The JSON serializer currently has no explicit maximum chapter count, title/category length, or content-byte limit, so unusually large stored writing could create large in-memory exports. Add bounded export handling and tests before treating export resource usage as hardened. No change was made to the export implementation in this review.

The reviewed page calls the active-session check before loading chapters, and the loader independently repeats it. The helper refreshes its idle timestamp when called; therefore page visits and data loads count as activity. This review does not establish that an already-rendered download control is revoked at the exact idle-time boundary without a subsequent rerun, nor can it revoke browser-delivered bytes. Tests currently cover serializer field allowlisting, empty exports, and invalid chapter rejection; they do not exercise the full Streamlit unlock-to-download lifecycle, timeout while the page remains open, or oversized export behavior.


### Private Journal encryption, key lifecycle and deletion — 2026-12-23

The Private Journal stores entry content in the `journal_entries.encrypted_content` field. The app derives PIN/recovery wrapping keys using PBKDF2-HMAC-SHA256 (310,000 iterations in the reviewed helper), wraps a generated Fernet master key separately under the PIN and recovery-code-derived keys, and uses the master key for journal-entry encryption. The reviewed journal read/save/delete helpers require login and an active private session; reads and deletes are scoped by the current account ID, and deletion uses both entry ID and account ID. Save and delete write their audit event in the same SQLite transaction as the data change; tests cover rollback when audit insertion fails and cross-account delete rejection.

The unlock path clears any previously loaded key before attempting a fresh unlock, applies persistent per-user lockout checks, verifies the PIN, unwraps the master key, and only places it in Streamlit session state after lockout reset and unlock audit operations succeed. The recovery path similarly clears the active session, validates the one-time recovery hash, rotates PIN and recovery credentials transactionally with an audit row, and clears the session after success. The idle-session helper clears the key and unlocked flag after its configured ten-minute inactivity window; logout/account-switch cleanup also clears the private key. These are application-level controls, not proof of secure memory erasure: Python/Streamlit cannot guarantee that immutable plaintext/key byte strings or copies held by the runtime are overwritten from process memory.

The vault-creation audit gap identified in this review has now been addressed on the recovery-platform-development branch: `create_private_vault` inserts the vault row and `private_vault_created` audit row on the same SQLite connection and commits them together. SQLite failures trigger rollback and return a generic safe failure message; the recovery code is not returned on failure. New regression tests cover successful paired writes, audit-trigger failure rollback, invalid PIN, and duplicate vault creation. CI for the implementation/test commits is pending at the time of this documentation update.

The reviewed journal input and save path do not enforce a maximum entry length or byte size. This leaves application-level bounds for plaintext input and encryption work unspecified; add a product-appropriate limit and tests if resource abuse or unusually large entries are in scope. The tests exercise helper behavior with isolated SQLite databases and AST-loaded production functions; they do not establish secure erasure of process memory, production database permissions/backups, or deletion from backups. Deleting a journal row is a database delete, not verified erasure from backups, filesystem snapshots, or storage media. No retention or backup-erasure schedule was established in this review.
