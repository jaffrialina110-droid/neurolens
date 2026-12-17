# NeuroLens Account Deletion — Safety and Implementation Policy

## Status

Account deletion is **not implemented**. This document records prerequisites; it is not a user-facing promise that an account can currently be deleted.

## Why deletion must not be added as a simple SQL statement

The main application database contains user-linked records in `user_settings`, `ai_messages`, `challenge_results`, `journal_entries`, `research_bookmarks`, and `appointment_requests`. Their existing foreign-key declarations do not consistently specify `ON DELETE CASCADE`. Enabling SQLite foreign-key enforcement therefore does not make a user-row delete safely cascade through these tables; it may be rejected. Other records, including audit and payment/ledger history, may need retention or de-identification rather than deletion. The app and legacy storage module also have separate SQLite database paths, so deletion must identify which database owns each record before any destructive operation.

## Required workflow before implementation

1. **Inventory and classify data:** map every table and storage location to its owner, sensitivity, retention purpose, and deletion/anonymization rule. Include journals, AI conversations, recovery check-ins/goals, consent and appointment history, professional applications, invoices, provider events, ledger entries, refunds, audit logs, uploaded media, and backups.
2. **User confirmation:** show the exact data categories affected, what must be retained, and what cannot be recovered. Require an explicit final confirmation.
3. **Re-authentication:** require a recent password/session re-authentication before the request can be submitted. Do not rely only on an already-open Streamlit session.
4. **Transactional execution:** perform eligible deletions/anonymization in a controlled transaction with rollback on failure. Do not leave a half-deleted account. Record a minimal non-sensitive audit event.
5. **Financial/legal retention:** retain only records required for accounting, fraud prevention, disputes, or applicable law; remove direct identifiers or restrict access where permitted. Obtain jurisdiction-specific legal review before defining retention periods.
6. **Sensitive recovery data:** ensure recovery check-ins, goals, consent grants, and appointment data are removed or de-identified according to the disclosed policy. Do not expose them to professionals or staff during deletion review.
7. **Session and access revocation:** revoke active sessions/tokens, clear private-session state, disable account access, and prevent reactivation through stale cookies or cached state.
8. **Verification:** test each table, foreign-key relationship, failure/rollback path, duplicate request, and retention exception using disposable accounts. Include a mobile-width confirmation review.

## Current technical guardrail

`modules.sqlite_config.configure_sqlite_connection()` enables and verifies SQLite foreign-key enforcement on every connection configured through the main app factory or legacy storage factory. This activates constraints that are already declared; it does not change existing schema rules or automatically clean old records. Do not add a hard-delete action until the complete table inventory, migrations, retention policy, and end-to-end tests are approved.

## Release boundary

All work remains on `recovery-platform-development`. No merge to `main` and no deployment is authorized by this document.
