# NeuroSocial Staging Database Adapter — Design and Gate

## Status

**Design only. Not implemented, not connected, and not deployed.**

This document defines the boundary required before the NeuroSocial UI can be connected to any hosted staging app. It does not authorize a database provider, credentials, schema migration, data copy, or production change.

## Current architecture findings

- `modules/neurosocial_page.py` is explicitly an unwired Streamlit UI adapter.
- `modules/legacy_friend_store.py` expects a SQLite connection and the legacy `users` table with TEXT account IDs and an `active` column.
- Friend-store writes use SQLite-specific transaction handling (`connection.in_transaction`, `BEGIN IMMEDIATE`, explicit commit/rollback).
- Friend-store schema setup uses SQLite-specific `PRAGMA`, `executescript`, `INSERT OR IGNORE`, SQLite partial indexes, and SQLite-specific schema introspection.
- `modules/storage.py` is a separate Phase 1 SQLite foundation with an INTEGER user ID and a different users schema. It is not a drop-in database for the legacy friend store.
- `modules/account_adapter.py` is a read-only context bridge; it does not authenticate users or open a database connection.
- `modules/authenticated_context.py` creates the typed legacy authenticated context. It must be constructed only after the active authentication/session checks succeed.

Therefore, simply setting `NEUROLENS_DB_PATH`, pointing the friend store at the Phase 1 database, or adding a hosted database URL will not create a safe or compatible staging connection.

## Implementation progress (staging branch)

- `modules/staging_database_config.py` is implemented and CI-verified: it accepts only an explicit staging marker and dedicated PostgreSQL URL, with no SQLite or legacy-secret fallback.
- `modules/postgres_neurosocial_services.py` provides a tested service seam matching the friend, privacy, request, block, report, and mini-game operations needed by a future PostgreSQL UI. Its account-label lookup uses PostgreSQL parameter binding and returns a generic label for unavailable accounts.
- `modules/staging_postgres.py` adds an isolated connection boundary: lazy optional psycopg loading, TLS required, a bounded connection timeout, a staging application name, no automatic commit, rollback cleanup, and connection close.
- Unit tests use an injected fake connector. They do not contact a database and do not prove provider isolation, PostgreSQL schema compatibility, real transaction behavior, hosted durability, or backup/restore.
- The connection factory is not imported by `app.py`, is not wired to the NeuroSocial UI, and does not initialize or migrate a schema.
- The psycopg driver is not yet a project dependency. Add and pin it only after the staging provider and deployment target are approved.

PostgreSQL friend/game repositories and `modules/postgres_neurosocial_services.py` now exist on the staging branch, with disposable-PostgreSQL integration tests and service-contract tests. The service facade accepts a caller-owned connection and delegates to the repositories; it does not authenticate users, manage transactions, close connections, or open a database itself. The repositories and service facade are still not connected to the Streamlit page. Migrations have not been run against a hosted database, and two-account hosted tests remain **not implemented**. Do not treat these isolated components as a usable hosted NeuroSocial backend.

## Required isolation model

1. Create a new staging-only managed database or isolated database instance.
2. Keep it separate from the production database, production backups, production secrets, and all real user data.
3. Configure credentials only in the staging host's secret manager. Never commit credentials to GitHub or place them in source files.
4. Use synthetic accounts and synthetic test records only.
5. Restrict database network access and credentials to the staging app/service.
6. Use a least-privilege database role for runtime access. Schema migrations must use a separate migration role/process.
7. Require TLS for remote database connections and rotate staging credentials if exposed.
8. Keep private journals, Private Healing, Private Vault, and private AI records outside this NeuroSocial staging test dataset.

## Connection factory contract

A future staging-only factory must:

- Fail closed when the staging environment marker or staging database configuration is missing.
- Refuse production environment names, production database identifiers, and known production connection settings.
- Never fall back to a local SQLite file or production credentials.
- Return a connection with explicit transaction behavior, foreign-key enforcement where supported, bounded connection timeouts, and safe cleanup.
- Never accept a database URL, user ID, or environment name from a browser-controlled field.
- Log only sanitized connection status and correlation IDs; never log passwords, tokens, full connection strings, or private records.
- Expose a health check that reports connectivity and schema version without returning user data.
- Be injectable in tests so tests can prove that production configuration is rejected.

## Database compatibility decision

The current friend store is SQLite-specific. Before using a managed PostgreSQL service, either:

- implement and test a PostgreSQL repository/adapter with equivalent constraints, transactions, indexes, parameter binding, and concurrency guarantees; or
- choose an isolated SQLite-compatible staging service only after verifying its durability, concurrency, backup, restore, and operational guarantees.

Do not use a naive SQL string substitution or wrap a PostgreSQL connection in a SQLite-looking interface. The adapter must preserve transaction atomicity and race-condition protections for duplicate/pending requests, blocking, rate limits, and game submissions.

No provider is selected by this document. A provider decision requires explicit review of data residency, access control, backup/restore, pricing, operational ownership, and compatibility.

## Authentication and identity boundary

- Authentication remains owned by the verified application login/session flow.
- The connection factory does not authenticate users.
- The request handler must call the existing session validation first, then create an immutable typed authenticated context server-side.
- Do not accept `legacy_user_id`, role, or identity source from query parameters, form inputs, hidden fields, or browser state as proof of identity.
- Every friend, block, report, and game operation must authorize the acting user and target record at the repository/service layer.
- Session revocation, account switching, and inactive-account checks must fail closed.

## Migration and schema requirements

- Maintain a separate staging migration history and version.
- Review schema and constraints before applying any migration.
- Do not copy or migrate production account rows, password hashes, journals, vault ciphertext, recovery verifiers, AI messages, or audit records into staging.
- Use synthetic fixture users whose schema matches the legacy TEXT account ID model.
- Test foreign-key enforcement, uniqueness, transaction rollback, concurrent duplicate requests, and cleanup behavior.
- Migrations must be backward-compatible where applicable and have a documented rollback/restore procedure.
- Never run automatic schema initialization from a public request path with elevated database privileges.

## Required automated tests for a future implementation

- Missing staging config fails closed.
- Production environment/config/database identifier is rejected.
- No silent SQLite fallback occurs.
- Connection cleanup occurs after success and exceptions.
- Transaction rollback leaves no partial friend request, block, report, or game mutation.
- Two concurrent duplicate/pending requests cannot create inconsistent state.
- Cross-account reads and mutations are denied.
- Revoked sessions and inactive accounts are denied.
- Database errors are sanitized and secrets are absent from logs.
- Schema version mismatch blocks writes and reports a safe health status.
- Backup restore is verified against a disposable synthetic staging copy.

## Required hosted acceptance gates

Do not connect `modules/neurosocial_page.py` to `app.py` until all are true:

- [ ] Owner has created a separate staging host and approved its provider.
- [ ] Staging-only database and credentials exist in the host secret manager.
- [ ] Database adapter and migrations are implemented and reviewed.
- [ ] Automated security, concurrency, and repository tests pass.
- [ ] Two-account hosted acceptance plan passes on the exact staging commit.
- [ ] Restart/redeploy persistence is verified.
- [ ] Backup and restore are verified on a disposable staging copy.
- [ ] Privacy and security review is complete.

Production remains untouched and release remains on HOLD until separate explicit approval.
