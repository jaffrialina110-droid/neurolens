# Account Deletion & Data Lifecycle Audit — 2026-12-18

## Scope and method

Reviewed the development branch implementations of:

- `modules/auth.py` and `modules/storage.py`
- `modules/sqlite_config.py`
- recovery, consent, professional, appointment, account-billing, consultation-billing, and payment-ledger table definitions.

This is a schema/code review, not a legal retention schedule, production security certification, or proof that a deletion workflow exists.

## Current account deletion status

**A user-facing account deletion workflow is not implemented.** The authentication module currently provides registration, authentication, current-user lookup, logout, and auth rendering; it has no account deletion function or authenticated deletion confirmation flow.

The shared SQLite connection configuration enables foreign-key enforcement. The recovery module also explicitly enables foreign keys for its own connection helper. Consequently, declared `ON DELETE CASCADE` relationships can work when deletion is executed through a correctly configured connection.

## Data groups and observed lifecycle behavior

| Data group | Tables | Current relationship / observation |
|---|---|---|
| Core profile and community | `user_profiles`, `posts`, `comments`, `reactions`, `journal_entries`, `appointments`, `activity_log`, `research_notes` | Storage schema declares user-linked cascade relationships. |
| Recovery | `recovery_checkins`, `recovery_goals` | User-linked cascades; recovery tests cover deletion of one user's records while preserving another user's records. |
| Consent | `patient_professional_consents` | Patient and professional both reference users with cascades. |
| Consent audit | `patient_consent_audit` | No foreign keys declared for consent, actor, or user. Audit rows can outlive the account/consent they describe. |
| Professional application | `professional_applications` | User-linked cascade. |
| Professional review audit | `professional_review_audit` | No foreign keys declared for application or owner. Retention/anonymization policy is not defined. |
| Appointment requests and availability | `secure_appointment_requests`, `professional_weekly_availability` | User-linked cascades for patient/professional/availability. |
| Appointment history and notifications | `appointment_status_history`, `appointment_notifications` | No foreign keys declared for request, actor, or recipient. These rows can remain after the associated request/account is deleted. This needs a deliberate migration and lifecycle policy. |
| Consultation pricing and invoices | `professional_consultation_pricing`, `consultation_invoices` | User-linked cascades; invoices also reference appointment requests with cascade. |
| Account fee and sponsorship | `account_fee_intents`, `recovery_sponsorship_requests`, `sponsorship_review_audit` | User/request cascades are declared. Sponsorship review audit currently cascades with its sponsorship request. |
| Payment/refund records | `payment_transactions`, `payment_provider_events`, `processed_provider_refunds`, `payment_ledger_entries`, `payment_refund_requests` | Payment transactions/provider events are not directly linked to user rows. Ledger/refund records have transaction relationships; refund requests have a user cascade. A blanket account cascade could destroy records needed for financial reconciliation. |

## Findings requiring decisions before implementation

1. **Authentication and authorization:** deletion must derive the account ID from the authenticated server-side session, never accept an arbitrary user ID from a form or URL. Require recent re-authentication and explicit confirmation.
2. **Appointment child records:** history and notifications currently lack declared foreign keys. Decide whether deleting an account/request should erase these rows, retain minimal operational audit, or anonymize them. Then implement a tested migration; simply adding foreign keys to the CREATE TABLE statements will not update existing databases.
3. **Financial records:** do not cascade-delete payment-provider events, processed refunds, or accounting ledger history by default. Define a retention and pseudonymization approach with qualified legal/accounting review before handling real payments.
4. **Audit records:** consent and professional review audit rows include actor identifiers; sponsorship audit includes actor email. Define purpose, access, retention period, and pseudonymization rules. Audit retention should not accidentally preserve unnecessary personal identifiers.
5. **Backups and exports:** no complete account export, backup-expiry, or deletion-from-backups workflow was found in the reviewed authentication/storage code. Document the actual deployment backup process before promising complete erasure.
6. **External systems:** deletion must eventually cover any configured email, analytics, payment, storage, or other providers. No complete external-provider deletion workflow is established by this review.
7. **User communication:** distinguish immediate removal from active application data, retention of legally/operationally required records, and expiry of backups. Do not promise instant erasure from every system.

## Safe implementation sequence

1. Agree on a written retention matrix for profile, recovery, appointments, consent, audit, and financial records.
2. Add an authenticated account-deletion request state machine (requested, cooling-off/pending, approved for execution, completed/cancelled) with recent re-authentication and a clear confirmation.
3. Add dry-run impact reporting and transactionally scoped deletion/anonymization routines.
4. Migrate appointment history/notification relationships based on the approved policy; preserve or anonymize only the minimum audit data required.
5. Keep payment records in a separately governed retention path; pseudonymize personal references where appropriate rather than cascading away the ledger.
6. Add tests for cross-user isolation, rollback on failure, idempotency, retained audit/financial data, and no orphaned operational records.
7. Document backup expiry and provider deletion; only then describe the workflow as complete.

## Release decision

**Not ready to claim account deletion or complete data erasure.** No account deletion UI/service exists in the reviewed auth module, and several related tables lack a defined lifecycle. Keep the feature unadvertised and do not enable real clinical data or live payments on the basis of this audit.


## Implementation addendum — 2026-12-18

The original audit's statement that no user-facing request flow existed is superseded by the current development implementation:

- `modules/account_deletion.py` records an authenticated request after current-password verification, exposes account-scoped status, and permits cancellation while Pending.
- `modules/auth.py` exposes the request and cancellation controls in the signed-in account view.
- A database trigger blocks direct deletion of a user row while that user's request remains Pending.
- The service supports both the production `storage.get_connection()` context-manager contract and raw SQLite connection factories used in tests.

**This is a request-and-review intake flow only.** It does not approve, execute, or complete account deletion; it does not export data, anonymize records, erase backups, or delete data from external providers. No administrator review/approval UI or deletion executor has been implemented. Do not describe the feature as account deletion or complete erasure.

Automated test coverage has been added, including a test for the production-style context-manager connection contract. The latest commits do not yet have a reported GitHub Actions run, so the new tests remain unverified by CI.

## Integration review addendum — main application account model

A follow-up review of the development-branch `app.py` found that the account-deletion module is not yet integrated with the main application's account model:

- The main app's `users.id` is declared as `TEXT PRIMARY KEY`; the request service currently accepts only positive integer user IDs.
- The main app stores `password_hash` and `password_salt` separately and verifies them through its own authentication helpers; the modular deletion service expects a combined `salt:digest` hash and imports `modules.auth.verify_password`.
- The main app defines its own session-based authentication and database connection helpers. The deletion UI currently added to `modules/auth.py` is not imported by `app.py` (the main app imports other feature modules directly).

Therefore the request UI/service in `modules/auth.py` must be treated as a separate modular-auth path, not as a confirmed user-facing feature in the main NeuroLens application. Do not expose it as active account deletion in the main app. Before adding an owner review queue, choose and document the canonical account/authentication layer, then adapt the service to its ID type, password verification, connection contract, and session identity. Add integration tests against the actual main-app schema and login flow. No account deletion or data erasure should be enabled until that work and the retention policy are complete.

## Main-app integration addendum — 2026-12-18

A separate request-intake path has now been added for the main app's actual account schema:

- `modules/main_account_deletion.py` uses the main app's TEXT user IDs, `password_hash` + `password_salt` fields, active-account check, and injected `verify_secret` function.
- The Account page in `app.py` renders the request/cancel controls only for a signed-in account, passing the current session user's ID.
- A separate `main_account_deletion_requests` table and database trigger protect a user row while a request is Pending.
- `tests/test_main_account_deletion.py` adds seven tests for password verification, inactive accounts, idempotency, account scoping, cancellation/retry, pending-delete protection, and invalid IDs.

This is still request intake only. There is no owner review queue, deletion executor, data export, approved retention matrix, backup expiry workflow, or external-provider deletion. The older modular-auth request path remains separate and should not be treated as the main app's account workflow.

The integration commits have no reported GitHub Actions run yet. Tests are added but not verified as passing.

## Owner review acknowledgement — 2026-12-18

The main app's Owner Control Center now includes an account-deletion request review panel. Access is checked against the configured `OWNER_EMAIL` and the signed-in user's email. The review action records reviewer identity, request ID, timestamp, and the fixed outcome `Retention review required; deletion not approved`.

This is deliberately not an approval or deletion workflow. The request remains Pending, the user row remains protected by the database trigger, and no personal or financial data is erased. A separate test checks that a non-owner cannot record a review and that the request remains Pending after the owner acknowledgement. Tests have been added but no CI run has yet verified the latest commits.

## Account data export and retention draft — 2026-12-18

A main-app JSON export has been added:

- `modules/main_account_export.py` builds an export for one account ID and queries only allowlisted main-app tables.
- The Account page exposes a JSON download to the signed-in account holder.
- Password hashes and salts are explicitly excluded.
- Journal entries are exported only in their stored encrypted form.
- The export notice states that separate modules and external providers may hold additional data.
- Tests cover account isolation, secret exclusion, and invalid/unknown account IDs.

A separate draft retention matrix is at `docs/ACCOUNT_DATA_RETENTION_MATRIX_DRAFT_2026-12-18.md`. It assigns no retention durations and is not an approved legal/accounting policy. It identifies decisions needed for appointments, audit history, private journal ciphertext, backups, external providers, and financial records.

The export and retention draft do not make deletion complete. No deletion executor has been implemented, and no CI run has yet been confirmed for these latest changes.
