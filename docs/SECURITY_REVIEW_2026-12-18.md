# NeuroLens Security Review — 18 December 2026

## Scope
Static source review of the development branch, focusing on payment ledger, account-fee intents, patient consent, recovery check-ins, appointment requests, and owner billing UI. This is not a penetration test, runtime test, legal review, or clinical safety validation.

## Confirmed safeguards
- Recovery check-ins are structured self-reports and query/update/delete operations are scoped by user ID.
- Consent records are scoped to patient and professional IDs; patient revocation updates an audit event.
- Appointment creation and professional responses re-check active appointment-coordination consent and verified/active professional status.
- Payment event processing checks an HMAC signature with constant-time comparison, checks PKR and expected amount, uses a database transaction, and treats duplicate event IDs idempotently.
- Owner professional-review, account-billing, and refund-review operations now check the authenticated user's normalized email against the configured owner email in their mutation/render paths.
- Professional status decisions and sponsorship review decisions have owner audit records; refund review is owner-gated.
- No live payment provider adapter or HTTP webhook endpoint is present in the reviewed payment module.

## Findings and required actions

### High priority before real payments
1. **No provider integration boundary deployed.** `verify_and_process_provider_event` is a helper expecting a provider-normalized payload; it is not itself a webhook endpoint and does not prove that an actual provider signature format, event ownership, or provider account configuration is correctly verified. Do not accept real money or mark real invoices paid until a provider-specific adapter, endpoint authentication, raw-body signature verification, replay policy, and end-to-end sandbox tests exist.
2. **Payment and refund lifecycle needs provider-specific reconciliation.** The current prototype supports full refunds only and records generic provider references. Before production, map original payment IDs and refund IDs separately, enforce provider/object/amount/currency consistency, prevent over-refunds and multiple refunds, and reconcile asynchronous, out-of-order, failed, and disputed events.
3. **No paid entitlement activation or professional payouts.** Ledger entries are accounting prototypes, not evidence of money movement. Paid plans, consultation payouts, tax handling, chargebacks, and financial reconciliation remain unimplemented.

### High priority before sensitive recovery data sharing
4. **Consent records do not grant or enforce data access.** Consent metadata and audit history exist, but the module explicitly does not provide recovery-record sharing endpoints. Do not expose recovery records to professionals or staff until every read/write endpoint enforces the exact active consent purpose, expiry, patient identity, professional verification, and revocation state server-side.
5. **No complete account deletion / retention workflow.** Recovery tables use foreign-key cascade declarations, but actual deletion, backup expiry, and retention policy are not implemented end-to-end. Define and test these before collecting sensitive recovery information at scale.

### Medium priority
6. **Recovery data is not application-level encrypted in this module.** It stores structured check-in fields in SQLite. Production deployment needs documented storage encryption, key management, access logging, backup protection, and least-privilege database access.
7. **Operational monitoring is incomplete.** Add alerting for failed signature checks, duplicate/replayed events, repeated authorization denials, unexpected refund states, and database errors without logging sensitive recovery content.
8. **Consent lifecycle requires continued end-to-end verification.** Ensure consent grant, access, appointment coordination, professional suspension, expiry, and revocation consistently enforce active account and verified-professional state at every server-side boundary.

## Test status
The development branch includes a GitHub Actions workflow running `python -m unittest discover -s tests -v`. Workflow run #78 completed successfully, including dependency installation and the unit-test step. This is automated unit-test evidence only; it is not a penetration test, provider sandbox test, production deployment validation, or clinical safety validation.

## Release decision
**Not production-ready for real payments, professional payouts, clinical care, or sensitive recovery-data sharing.** Keep payment-provider integration, paid account activation, record sharing, and production rollout disabled until the findings above are addressed and tested.

## Authentication follow-up — 23 December 2026

A follow-up static review covered account registration, password verification, and the Streamlit login path.

### Confirmed safeguards and changes
- Registration normalizes username and email to lowercase and checks both identity fields inside a SQLite `BEGIN IMMEDIATE` write transaction before inserting the account and related rows.
- Authentication rejects zero or multiple case-insensitive identity matches and rejects inactive accounts.
- Password verification uses PBKDF2-HMAC-SHA256 with 310,000 iterations and constant-time digest comparison.
- Failed login schedules removal of the password widget value on the next rerun.
- Unknown and ambiguous identifiers now perform a dummy PBKDF2 verification; inactive accounts perform their normal password verification before rejection. This reduces obvious early-return timing differences but does not make authentication timing constant.
- Regression tests cover ambiguous identities, unknown identifiers, inactive accounts, and registration identity collisions.

### Remaining authentication risks
1. **No account-login rate limiter was found in the reviewed application path.** Do not add an account-wide lockout without a design that avoids allowing an attacker to deny service to the account owner.
2. **No trusted client-IP integration was found in the application code.** A future IP/device limiter must use a deployment-verified proxy boundary and shared persistent storage. Do not trust arbitrary `X-Forwarded-For` input or rely solely on per-session counters.
3. **Login audit logging is best-effort in the current path.** A failed audit insert does not prevent a successful login; operational monitoring must account for possible missing login events. Logout cleanup is intentionally not blocked by audit failure.
4. **Timing mitigation is partial.** Database lookup, multiple-match handling, runtime scheduling, and infrastructure behavior can still produce measurable timing differences.

### Verification and release status
GitHub Actions runs #503 through #507 passed on the development branch at the time of this review. These are automated unit-test results, not a penetration test or production deployment verification. Draft PR #5 remains open and unmerged.

The authentication work does not close the payment, retention, encryption, consent, or production-readiness findings above. Keep production-sensitive integrations disabled until their separate release gates are met.

## Audit-log follow-up — 23 December 2026

A focused static review examined the main `audit_logs` schema, the shared audit helper, account login/logout, private-vault actions, and staff-management mutations.

### Confirmed safeguards
- Account creation inserts the account, default settings, and `account_created` audit event in one transaction; audit failure rolls the registration back.
- Private-vault creation, recovery credential rotation, journal-entry creation/deletion, and staff-management writes insert their corresponding audit event in the same transaction as the state change.
- Private-vault unlock requires a successful audit insert before placing the decrypted master key in Streamlit session state.
- The owner security overview reads recent audit records; the reviewed owner view does not expose an audit-edit control.

### Findings and limitations
1. **Audit rows are not database-enforced append-only.** The reviewed schema defines `audit_logs` without UPDATE/DELETE prevention triggers. The reviewed application paths did not reveal a user-facing audit-edit operation, but that is not tamper resistance against another SQL path or a privileged database operator.
2. **Login audit insertion is best-effort.** The login path establishes the authenticated session before calling `create_audit_log` and does not check its Boolean result. A database failure can therefore leave a successful login without a corresponding event. This is an observability gap, not evidence that login authorization is bypassed.
3. **Logout deliberately prioritizes local cleanup.** Audit failure does not block logout or account-scoped session cleanup. This is appropriate for session safety, but logout events may be absent during database failure.
4. **Audit events are not a complete activity ledger.** The reviewed shared helper and direct inserts cover selected security-sensitive actions; the existence of an audit table does not establish comprehensive coverage of every administrative, account, or data-access event.
5. **No tamper-evident external sink was verified.** The reviewed design does not establish off-host log forwarding, cryptographic chaining, immutable storage, or independent retention/monitoring.

### Recommended release work
- Define which events are mandatory for security, privacy, payment, and administrative accountability, including expected behavior when logging fails.
- Add monitoring for audit-write failures without exposing raw database errors or sensitive record content.
- Design append-only protection together with a documented correction/reversal procedure, migration and backup/restore tests. Do not apply blanket triggers before confirming all legitimate maintenance and migration paths.
- Consider off-host, access-controlled log forwarding and a retention policy; verify deployment configuration before claiming tamper resistance.

### Verification boundary
This is a source-code review of the development branch, not an inspection of the live SQLite database, backup snapshots, deployment permissions, or external log infrastructure. No production migration or deployment was performed.

## Database and error-log follow-up — 23 December 2026

### Confirmed configuration
- The main application stores its SQLite database at the application directory's `neurolens_data.db` path.
- The shared SQLite connection helper sets `row_factory` and enables/verifies declared foreign-key enforcement for connections that use it.
- `.gitignore` excludes the main database and its SQLite WAL, SHM, and journal sidecar files. This reduces accidental Git commits; it does not encrypt the database or secure deployment backups.

### Changes made
- Removed raw exception text from optional-extension and module-initialization console messages. These messages now report that details were suppressed.
- Added regression tests that inject exception strings containing a mock private database path and verify that the strings do not appear in captured output.

### Remaining risks / verification limits
1. **Backup security is unverified.** No backup job, backup destination, encryption-at-rest configuration, access policy, retention schedule, or restore drill was established by this source review.
2. **SQLite durability and concurrency settings need deployment-specific review.** The shared helper currently enables foreign keys; it does not explicitly configure or verify a WAL/checkpoint policy, synchronous level, busy timeout, or secure-delete behavior. These should be chosen based on the actual hosting filesystem and backup procedure, not applied blindly.
3. **Database file protection is outside the repository evidence.** File permissions, host/container isolation, volume encryption, snapshots, and provider-level backup access were not inspectable here.
4. **The app's database path is local to the application directory.** Production suitability depends on whether the hosting platform provides durable, private writable storage and how that storage is backed up. This was not verified.
5. **Other third-party libraries or platform logs may have independent logging behavior.** The change only covers the two raw exception print sites reviewed in the main application.

### Verification boundary
The source review does not establish the security or recoverability of any live database or backup. No live data, hosting configuration, backup, or restore operation was accessed or changed.

## SQLite, backup, and error-surface follow-up — 23 December 2026

A static review checked the shared SQLite connection setup, the main database path, repository ignore rules, database helper functions, and the application's explicit exception/logging sites.

### Confirmed safeguards
- The shared SQLite connection helper sets `row_factory` and enables `PRAGMA foreign_keys = ON`, then verifies that enforcement is enabled for that connection.
- The main application database filename and its SQLite sidecar files (`-wal`, `-shm`, and journal) are included in `.gitignore`.
- The reviewed optional-extension and initialization exception handlers suppress exception details rather than printing raw exception objects or tracebacks.
- The generic `db_execute` helper returns a generic user-facing error for SQLite failures, including connection-opening failures.

### Findings and limitations
1. **No backup/restore implementation or policy was verified in the reviewed application source.** The code review cannot establish whether the hosting platform takes snapshots, where backups are stored, who can access them, how long they are retained, or whether restoration is tested. Git ignore rules prevent ordinary Git tracking; they are not a backup or confidentiality control.
2. **SQLite durability settings are not explicitly configured by the shared helper.** No explicit journal-mode, synchronous, or secure-delete policy was found there. SQLite defaults and host filesystem behavior may apply; this review does not establish the actual runtime values or storage durability.
3. **Read-helper failures can propagate.** `db_fetch_one` and `db_fetch_all` do not wrap connection creation/query execution in a generic error boundary. Some callers handle selected exceptions, but not every call site was proven to convert every failure into a safe user message. This is a robustness/error-handling review item; the inspected helpers do not themselves display raw SQL or exception text.
4. **Foreign-key enforcement is per connection.** The helper enables and verifies it for connections created through that function. This does not prove that every separately created connection, external maintenance script, or production database client enables it.
5. **No production database access controls were verified.** Source code and repository ignore rules cannot establish host filesystem permissions, encryption at rest, secret isolation, or access by deployment operators.

### Recommended release work
- Document the hosting platform's database persistence and backup behavior; define encrypted backup storage, least-privilege access, retention, deletion, and restore-point objectives.
- Perform a controlled restore test against a non-production copy and verify foreign-key integrity and application startup before relying on backups.
- Record and test intended SQLite PRAGMA values in the actual deployment environment before changing journal or durability settings. Avoid enabling `secure_delete` or changing journal mode without evaluating performance, WAL handling, backup behavior, and data-remanence expectations.
- Review all read-helper call sites and standardize safe handling of connection/query failures without swallowing errors needed for fail-closed security decisions.
- Verify deployment filesystem permissions, platform encryption, secrets handling, and backup access independently of this repository review.

### Verification boundary
This was a source/repository review only. No live database, hosting-platform snapshot, filesystem permission, backup store, or production PRAGMA state was inspected. No database setting or production data was changed.

