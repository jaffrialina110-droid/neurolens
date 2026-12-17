# NeuroSocial Staging Database Adapter — Design and Gate

## Status

**Partially implemented on the staging branch; hosted deployment remains blocked.**

The PostgreSQL repositories, service facade, UI adapter, and a fail-closed
staging runtime route are present in the staging branch. The route is exposed
in staging navigation but remains disabled by default. No hosted staging
provider, database, credentials, identity links, or public preview deployment
has been configured.

This document defines the boundary required before the existing gated NeuroSocial staging route can be enabled against a hosted staging database. It does not authorize a database provider, credentials, schema migration, data copy, or production change.

## Current architecture findings

- `modules/neurosocial_page.py` is the legacy SQLite-oriented Streamlit UI adapter; the PostgreSQL staging UI is separately implemented in `modules/postgres_neurosocial_page.py` and exposed through the gated runtime.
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
- `modules/postgres_neurosocial_runtime.py` is called by the staging application's NeuroSocial page route. The runtime returns a disabled notice unless `NEUROLENS_ENABLE_POSTGRES_NEUROSOCIAL=1` is explicitly set.
- The route checks the existing authenticated session before opening the staging connection. It uses the server-side authenticated-context bridge and does not accept browser-supplied identity as proof of account ownership.
- The runtime uses only the explicit staging PostgreSQL configuration and fails closed; it does not fall back to SQLite or production credentials.
- The staging feature flag must remain absent/disabled until the separate hosted database, staging-only secrets, and verified synthetic identity links are ready.
- The PostgreSQL driver is installed in CI for disposable integration testing. It must be added to the hosted app's deployment dependencies only as part of an approved staging-provider/deployment change.

PostgreSQL friend/game repositories and `modules/postgres_neurosocial_services.py` now exist on the staging branch, with disposable-PostgreSQL integration tests and service-contract tests. The service facade accepts a caller-owned connection and delegates to the repositories; it does not authenticate users, manage transactions, close connections, or open a database itself. The repositories and service facade are connected to the staging route through the gated runtime. Migrations 001–009 have been applied and tested against disposable PostgreSQL in CI, including two-account repository and moderator-role integration coverage. They have **not** been applied to a hosted database, and two-account hosted acceptance tests remain **not implemented**. The route is not yet a usable hosted NeuroSocial service.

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

## Automated coverage already implemented

The staging branch contains automated coverage for:

- Missing staging configuration and disabled-by-default runtime behavior.
- Authentication checks before any staging database connection is opened.
- Explicit staging-only PostgreSQL connection configuration and TLS requirement.
- Connection cleanup and rollback behavior.
- PostgreSQL migrations 001–009 against a disposable CI PostgreSQL database.
- Friend request, friendship, blocking, muting, reporting, moderation, and game repository/service behavior.
- Cross-account access denial, private challenge visibility, server-side scoring, duplicate/concurrent operations, and moderator-role permissions.
- Sanitized runtime failure messaging.

These automated checks do not establish hosted-provider configuration, hosted identity-link provisioning, restart durability, or successful backup/restore.

## Remaining tests and hosted verification

- [ ] Verify selected-provider configuration and migration execution on an isolated hosted staging database.
- [ ] Verify schema-version mismatch blocks writes and reports a safe health status.
- [ ] Run the two-account hosted acceptance plan on the exact staging commit.
- [ ] Verify restart/redeploy persistence.
- [ ] Verify backup restore against a disposable synthetic staging copy.
- [ ] Complete privacy and security review, including account lifecycle and retention behavior.

## Required hosted acceptance gates

Do not enable the staging NeuroSocial feature flag or treat the route as a hosted service until all are true:

- [ ] Owner has created a separate staging host and approved its provider.
- [ ] Staging-only database and credentials exist in the host secret manager.
- [x] PostgreSQL repository/service adapter, migrations 001–009, and gated staging route are implemented and covered by CI.
- [ ] Hosted database adapter configuration and migration execution are reviewed for the selected provider.
- [ ] Automated security, concurrency, and repository tests pass.
- [ ] Two-account hosted acceptance plan passes on the exact staging commit.
- [ ] Restart/redeploy persistence is verified.
- [ ] Backup and restore are verified on a disposable staging copy.
- [ ] Privacy and security review is complete.

Production remains untouched and release remains on HOLD until separate explicit approval.

## CI evidence and reporting boundary

CI run #1434 completed successfully for commit
`2f47328123b049bc39165169b6fa3a4c49fdf07f`: 1,004 tests passed, the
dependency vulnerability audit reported no known vulnerabilities, and
compilation checks passed. The PostgreSQL integration suite used a disposable
CI database.

That run predates the later documentation-only commits. Check the CI run for
the exact latest staging commit before reporting the latest branch as
CI-verified. CI success is not proof of hosted deployment, hosted durability,
real-user identity mapping, or backup/restore.
