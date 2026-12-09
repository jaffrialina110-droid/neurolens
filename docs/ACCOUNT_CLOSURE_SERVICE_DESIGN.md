# NeuroLens account-closure service — design contract

**Status:** design only; not implemented or approved for destructive execution  
**Branch:** `neurolens-staging-preview`  
**Evidence basis:** `docs/ACCOUNT_CLOSURE_DATA_INVENTORY.md`, inspected legacy `app.py` and account-isolation tests  
**Safety boundary:** no production database, hosted staging database, live account, credential, or user record was accessed or changed.

## 1. Purpose and non-goals

Define a safe server-side contract before any end-user account-closure endpoint or destructive database operation is written.

This document does not:
- authorize account deletion, anonymization, export, or retention decisions;
- claim that the inspected source inventory is the complete runtime or hosted schema;
- create a migration, endpoint, job table, background worker, or UI;
- promise immediate erasure from backups, logs, payment systems, or third-party processors.

The current implementation has account session revocation controls, but no identified end-user account-close/delete workflow in the inspected legacy `app.py`.

## 2. Required invariants

1. **Re-authorize:** closure requires a fresh, server-verified identity check. A client-supplied user ID is never sufficient.
2. **Protect privileged accounts:** Owner and staff accounts require a separately approved administrative process; ordinary self-service closure must not disable the last Owner or silently remove operational ownership.
3. **Revoke first:** before destructive work, invalidate existing sessions by changing the authoritative account state and incrementing `session_generation` in a committed operation. Existing `require_login()` checks must continue to reject inactive/stale sessions.
4. **Fail closed:** once revocation commits, a later failure must not restore access automatically. The account remains unable to authenticate until an explicitly authorized recovery/cancellation process is designed.
5. **Atomic local deletion:** all approved deletions within one database must run in a single transaction with foreign-key checks enabled. Never assume cascades that are not declared.
6. **Idempotent retry:** repeated execution for the same closure request must not double-process, delete another account's data, or produce contradictory status.
7. **Ownership-scoped predicates:** every account-owned mutation must include the authenticated/resolved account identifier in its predicate. Never rely on a record ID alone.
8. **Private-data protection:** journal, Personal Healing, private vault material, and AI content must not be copied into logs, audit messages, exports, or staff dashboards.
9. **Honest completion:** distinguish access revocation, application-database deletion, third-party processor handling, and backup expiry. Do not report “fully erased” until each applicable layer is verified.
10. **No production execution:** synthetic isolated tests and explicit owner acceptance are prerequisites to any real deployment.

## 3. Proposed lifecycle (not implemented)

`REQUESTED` → `REAUTHENTICATED` → `ACCESS_REVOKED` → `DISPOSITION_PENDING` → `APPLICATION_DATA_PROCESSED` → `BACKUP_RETENTION_PENDING` → `CLOSED`

Failure state: `CLOSURE_BLOCKED`. It must retain the revocation state and a non-sensitive error code; it must not expose private data or silently reactivate the account.

- `REQUESTED`: receive an authenticated intent; do not delete or change data.
- `REAUTHENTICATED`: verify recent authentication and closure confirmation server-side.
- `ACCESS_REVOKED`: atomically mark the account inactive and increment `session_generation`; commit this before destructive processing.
- `DISPOSITION_PENDING`: resolve the approved table-by-table policy, legal/operational holds, ownership transfers, and any eligible export.
- `APPLICATION_DATA_PROCESSED`: perform only approved, account-scoped actions in a transaction; record a minimal non-sensitive completion marker.
- `BACKUP_RETENTION_PENDING`: track backup/snapshot expiry and restore suppression according to a separately approved retention policy.
- `CLOSED`: all declared closure obligations have evidence and no unresolved hold remains.

Do not add these states to the current database until the schema, persistence mechanism, operator workflow, and recovery behavior have been reviewed. A durable request ledger may be necessary, but its schema and location are intentionally unspecified here.

## 4. Preliminary disposition register

These are review categories, **not approved deletion instructions**. Every row requires a named policy decision before implementation.

| Data group | Source tables identified | Required decision before coding |
|---|---|---|
| Account identity and preferences | `users`, `user_settings` | Account tombstone vs identity deletion; legal/operational holds; prevent re-registration/session reuse |
| AI content | `ai_conversations`, `ai_messages` | Delete vs export/retention; resolve message/conversation dependencies and any provider-side copies |
| Cognitive activity | `challenge_results` | Delete vs irreversibly anonymize; define whether aggregate research use is permitted |
| Private writing | `journal_entries`, `personal_healing_entries` | Explicit user-facing scope; ciphertext deletion; key/vault coordination; backup propagation |
| Vault security material | `journal_vault`, `private_vault_lockouts` | Coordinate key destruction, encrypted content disposition, lockout cleanup, and recovery behavior |
| Saved research | `research_bookmarks` | Candidate for account-scoped deletion, subject to export decision |
| Appointments and payments | `appointment_requests` | Retention obligations, refunds/disputes, minimum necessary fields, processor records |
| Security evidence | `audit_logs`, `login_rate_limits` | Retention period, minimization/pseudonymization, identifier-safe cleanup; do not blindly erase audit evidence |
| Staff operations | `staff_members`, `staff_tasks` | Privileged-account process; reassign work; preserve required attribution and audit history |
| Research ownership | `research_projects` | Transfer, archive, attribution, collaborator notification, and publication obligations |
| Platform metadata | `extension_registry`, `schema_migrations` | Platform-owned; do not delete as part of an individual account closure |

The 18 tables above are the definitions found in the inspected legacy `app.py`; other initialization functions, modules, plugins, or hosted schemas may contain additional account-related records. Reconcile against a disposable synthetic database before any implementation.

## 5. Transaction and failure-handling contract

- Resolve the account from trusted server-side authentication, then re-check that the account is eligible for this closure path.
- Commit access revocation separately and before destructive processing. This avoids a rollback accidentally restoring an active session after the user has requested closure.
- Within the application database, verify foreign-key enforcement and execute only the approved dependency-ordered actions in one transaction.
- On any deletion-stage exception, roll back the entire deletion transaction, preserve the revoked state, mark the request blocked/retryable, and emit only a non-sensitive operational error code.
- Before retry, re-read the request state and current database state; never blindly replay partially completed external side effects.
- External systems and backups cannot participate in a local SQLite transaction. Track their outcomes separately with idempotency keys and documented retry/expiry semantics.
- Restore procedures must reapply deletion/tombstone records before restored data becomes available. A restore must not silently resurrect a closed account or its private content.
- If an approved disposition cannot be completed, tell the user what remains pending in plain language; do not label the account fully closed.

## 6. Minimum test contract

Use synthetic accounts A and B and synthetic content only.

1. Unauthenticated and stale-session requests cannot initiate closure.
2. A cannot request or process closure for B by changing a submitted ID.
3. Re-authentication failure leaves account data unchanged and access state unchanged.
4. Successful revocation increments A's session generation and invalidates A's prior sessions; B remains unaffected.
5. Owner/Staff and last-Owner protections block ordinary self-service closure.
6. Every approved deletion predicate is scoped to A; B's rows and private ciphertext remain byte-for-byte unchanged.
7. Foreign-key violations, injected write failures, and mid-transaction exceptions roll back the application-data transaction.
8. A failed deletion job leaves A revoked and can be retried without duplicate effects.
9. Repeated requests are idempotent and cannot process a different account.
10. Audit output contains no private content, password material, vault keys, recovery verifiers, or raw login identifiers.
11. Backup/restore tests prove closure markers are reapplied and closed-account data is not re-exposed.
12. Retention holds, export requests, appointment/payment disputes, and ownership transfers follow the approved policy rather than a generic delete-all path.

## 7. Release gates

Before implementation:
- approve the disposition register and user-facing closure language;
- complete the synthetic schema inventory and reconcile every account-related table;
- define privileged-account, retention, export, payment, and third-party processor handling;
- specify durable request tracking, retry, restore suppression, and operator controls.

Before hosted staging acceptance:
- run the full synthetic two-account and failure-injection suite;
- verify durable storage across restart/redeploy;
- complete isolated backup and restore tests;
- verify deletion/retention propagation across all configured systems;
- obtain explicit owner review of the test evidence.

**Current decision: HOLD.** This design is not executable authorization. No account-closure code, schema migration, database operation, or deployment was performed.
