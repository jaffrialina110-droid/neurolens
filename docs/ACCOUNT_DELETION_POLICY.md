# NeuroLens Account Deletion — Safety and Implementation Policy

## Status

Account deletion is **not implemented**. This document records the verified schema inventory and prerequisites; it is not a user-facing promise that an account can currently be deleted.

## Confirmed database boundaries

The branch currently defines at least two independent SQLite database paths:

1. **Main application database:** `APP_DIR / "neurolens_data.db"`, created by `app.py:get_local_db()`. The recovery, professional, consent, appointment, billing, and payment modules receive a connection factory and are integrated against this main application's `users` table.
2. **Legacy/social storage database:** `NEUROLENS_DB` environment variable, defaulting to `neurolens.sqlite3`, created by `modules/storage.py:get_connection()`. It has its own separate `users` table with integer IDs, unlike the main app's text IDs. Do not assume an account ID maps between these databases.

A deletion workflow must identify the correct account identity and database independently. A single transaction cannot cover both SQLite files atomically.

## Main application database — confirmed tables

| Table | User/account relationship | Current deletion concern |
|---|---|---|
| `users` | Primary account record | Root identity; deletion must be gated and reviewed |
| `user_settings` | `user_id` FK to users | No `ON DELETE CASCADE`; default restrictive behavior |
| `ai_conversations` | `user_id` column, no declared FK | Orphan risk unless explicitly handled |
| `ai_messages` | FKs to conversations and users | No cascade; conversation relationship also restrictive |
| `challenge_results` | `user_id` FK | No cascade |
| `journal_entries` | `user_id` FK; encrypted content | Sensitive; retention/deletion rule required; no cascade |
| `research_bookmarks` | `user_id` FK | No cascade |
| `appointment_requests` | `user_id` FK | No cascade; distinguish from secure appointments |
| `audit_logs` | Nullable `user_id`, no declared FK | Audit retention and de-identification decision required |
| `journal_vault` | `user_id` FK; key-wrapping material | Highly sensitive; no cascade; cryptographic erasure policy required |
| `ebook_chapters` | `user_id` FK; encrypted content | User content; no cascade |

## Main application database — module tables

These tables are created by modules using the main app's connection factory:

| Table | Relationship | Current deletion concern |
|---|---|---|
| `recovery_checkins` | User FK with `ON DELETE CASCADE` | Sensitive recovery self-report; decide deletion vs disclosed retention |
| `recovery_goals` | User FK with `ON DELETE CASCADE` | Personal recovery data |
| `professional_applications` | User FK with `ON DELETE CASCADE` | Credential/application records may require restricted retention |
| `patient_professional_consents` | Patient and professional FKs, both cascade | Consent evidence may need retention even if account data is removed |
| `patient_consent_audit` | Consent and actor IDs, no declared FKs | Audit trail may become orphaned; retention/de-identification required |
| `secure_appointment_requests` | Patient and professional FKs, both cascade | Appointment/dispute evidence could be lost on cascade |
| `professional_consultation_pricing` | Professional FK with cascade | Configuration data |
| `consultation_invoices` | Patient, professional, appointment FKs, all cascade | Financial records must not be blindly cascade-deleted |
| `platform_fee_settings` | Global setting key; no user FK | Platform configuration, not an individual account record |
| `account_fee_intents` | User FK with cascade | Payment/account activation evidence |
| `recovery_sponsorship_requests` | User FK with cascade | May contain access/support decision history |
| `payment_provider_events` | Provider event/object references; no user FK | Provider audit/replay evidence; retention and identifier strategy required |
| `payment_transactions` | Object reference; no user FK | Financial transaction record; do not delete blindly |
| `payment_ledger_entries` | Transaction FK, no cascade declared | Financial ledger; default restrictive behavior |
| `payment_refund_requests` | User FK with cascade | Refund/dispute evidence may need retention |

## Legacy/social storage database — confirmed tables

The legacy database has a separate integer-ID `users` table. The following tables declare `ON DELETE CASCADE` to that database's own users or posts:

- `user_profiles`
- `posts`
- `comments`
- `reactions`
- `journal_entries`
- `appointments`
- `activity_log`
- `research_notes`

These cascades are enabled only on connections that apply the shared SQLite configuration. This legacy account store is not proven to be linked to the main app's text-ID accounts; do not combine or migrate identities without an explicit mapping.

## Important schema risks

- Existing main-app foreign keys mostly omit `ON DELETE CASCADE`. Enabling foreign-key enforcement activates constraints; it does not create cascade rules.
- `ai_conversations.user_id`, `audit_logs.user_id`, and `patient_consent_audit` identifiers are not all protected by foreign keys.
- The consent audit, payment provider events, payment transactions, and ledger tables are evidence/audit-oriented. Deleting their parent account or business object may leave orphaned references or destroy information needed for accounting, disputes, fraud review, or consent accountability.
- `consultation_invoices` currently cascades from both users and appointment requests. This is unsafe as a financial-retention policy if account deletion is implemented without first changing the schema and defining an approved retention/anonymization path.
- Table inventory above covers the database schemas found in the inspected app and modules. Uploaded files, external payment-provider records, backups, logs, connected services, and any additional modules not yet inventoried require separate review.

## Required workflow before implementation

1. **Complete the inventory:** inspect every module, upload/media store, backup, external provider, and deployment database. Confirm all tables and all `user_id`/owner references from the exact release commit.
2. **Classify each record:** map owner, sensitivity, legal/accounting purpose, retention period, and deletion/anonymization rule. Include journals, AI conversations, recovery check-ins/goals, consent grants/audits, appointment history, professional applications, invoices, provider events, ledger entries, refunds, audit logs, uploaded media, and backups.
3. **Approve the retention policy:** obtain jurisdiction-specific legal review before setting retention periods or deciding which financial, consent, professional-verification, or audit records must remain.
4. **User confirmation:** show exact data categories affected, what must be retained, and what cannot be recovered. Require explicit final confirmation.
5. **Re-authentication:** require recent password/session re-authentication; an already-open Streamlit session alone is insufficient.
6. **Safe execution:** use a staged deletion/anonymization job with idempotency, a per-account status, checkpoints across database boundaries, rollback within each database transaction, and recovery handling if one database succeeds while another fails. Never present a cross-database operation as one atomic transaction.
7. **Sensitive recovery data:** remove or de-identify check-ins, goals, consent, and appointment data according to the disclosed policy. Do not expose them to professionals or staff during deletion review.
8. **Session/access revocation:** revoke active sessions/tokens, clear private-session state, disable account access, and prevent reactivation through stale cookies or cached state.
9. **Verification:** test each table, FK relationship, failure/rollback path, duplicate request, retention exception, orphan scan, and mobile-width confirmation using disposable accounts.

## Current technical guardrail

`modules.sqlite_config.configure_sqlite_connection()` enables and verifies SQLite foreign-key enforcement on connections configured through the main app factory and legacy storage factory. This activates constraints already declared; it does not alter schemas, clean historical orphan rows, or implement account deletion.

Do not add a hard-delete action until the complete inventory, migrations, retention policy, identity mapping, and end-to-end tests are reviewed and approved.

## Release boundary

All work remains on `recovery-platform-development`. No merge to `main` and no deployment is authorized by this document.


## Repository inventory review — 2026-12-17

This is a code-level inventory of the database declarations inspected on the development branch. It is not yet a runtime inventory: tables created dynamically by extensions, deployed database state, uploaded files, backups, and external provider records still require separate discovery.

### Main application database (app.py / get_local_db)

The inspected core schema declares:

- `users`: account root; no dependent rows should be hard-deleted until retention and identity policy is approved.
- `user_settings`: FK to users, currently default RESTRICT behavior (no ON DELETE action).
- `ai_conversations`: has `user_id` but no declared FK to users.
- `ai_messages`: FKs to both `ai_conversations` and `users`, both default RESTRICT; conversation ownership is not enforced by a composite FK.
- `challenge_results`, `journal_entries`, `research_bookmarks`, `appointment_requests`: FK to users, default RESTRICT. Journal content is encrypted and needs a key/retention review before deletion design.
- `audit_logs`: nullable `user_id`, no declared FK; retention/anonymization policy required.
- `journal_vault` and `ebook_chapters`: declared later in app.py with user ownership FKs; inspect their full columns and encryption/storage behavior before migration.
- `staff_members`, `staff_tasks`, `research_projects`: integer user/actor references are stored without declared FKs in the inspected DDL. The main users table uses TEXT IDs, so these legacy integer relationships need explicit reconciliation, not implicit cascade.
- `extension_registry` and `schema_migrations`: operational metadata, not ordinary user-owned content.
- A second legacy `appointment_requests` initializer exists later in app.py and uses INTEGER `user_id`, unlike the core TEXT-ID table with the same name. This schema collision requires migration/runtime investigation before any deletion logic.

### Recovery, professional, consent, appointments, billing and ledger modules

- `recovery_checkins`, `recovery_goals`, `professional_applications`, `patient_professional_consents`, `secure_appointment_requests`, `professional_consultation_pricing`, `consultation_invoices`, `account_fee_intents`, `recovery_sponsorship_requests`, and `payment_refund_requests` declare user FKs with ON DELETE CASCADE in the inspected modules.
- `consultation_invoices` also references `secure_appointment_requests` with ON DELETE CASCADE. **Correction to earlier preliminary notes:** invoice rows are not protected from cascade deletion by the inspected schema. This is a material financial-record retention risk; do not hard-delete user or appointment rows until invoice retention, anonymization, and ledger linkage are designed.
- `payment_ledger_entries` references `payment_transactions` with default RESTRICT. `payment_provider_events` and `payment_transactions` use object type/object ID references rather than FKs to invoices or fee intents. These financial/audit rows need a retention strategy independent of account deletion.
- `patient_consent_audit` stores consent and actor identifiers without declared FKs in its inspected DDL; preserve the minimum legally/operationally required audit trail while removing direct identifiers where policy permits.

### Separate legacy storage database (modules/storage.py)

The legacy storage module initializes its own users table and social/profile content. Inspected tables include `users`, `user_profiles`, `posts`, `comments`, `reactions`, `journal_entries`, `appointments`, `activity_log`, and `research_notes`. Most declared user/post relationships use ON DELETE CASCADE. This database has its own integer user IDs and must not be assumed to share identity with the main app's TEXT user IDs.

### Required migration sequence (not implemented)

1. Enumerate every database path and extension-owned storage at runtime, including deployed and backup copies.
2. Resolve the duplicate appointment table/schema collision and TEXT-vs-INTEGER identity split.
3. Add explicit ownership constraints where appropriate; validate and report orphan rows before enabling constraints in production.
4. Separate deletable user content from financial, consent, security, and audit records that require retention or pseudonymization.
5. Replace destructive cascades on invoices/financial records with a documented retention-safe relationship model before enabling account deletion.
6. Define export, confirmation, re-authentication, session revocation, legal holds, backup expiry, and recovery-record deletion behavior.
7. Implement deletion only after policy approval and tests against a copy of real schema/migration history.

No account deletion workflow or destructive migration is implemented by this inventory update. Runtime tests and deployed-database inspection remain outstanding.
