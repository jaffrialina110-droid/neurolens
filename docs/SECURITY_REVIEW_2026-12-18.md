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

## API-key and credential exposure follow-up — 23 December 2026

A repository-source review checked the current tracked file tree, `.gitignore`, the main application's secret loader, Gemini/Supabase initialization, and the legacy private-session security module.

### Confirmed safeguards
- The main application reads `GEMINI_API_KEY`, `SUPABASE_URL`, `SUPABASE_KEY`, and owner/payment configuration through Streamlit secrets with environment-variable fallback; no literal provider API key was identified in the inspected main configuration.
- `.gitignore` excludes `.env`, `.envrc`, `.streamlit/secrets.toml`, and the main/legacy SQLite database files.
- The current tracked repository tree did not contain an obvious `.env` or `secrets.toml` file.
- The inspected main Gemini client receives the configured key explicitly rather than embedding it in source.

### Findings and limitations
1. **Legacy private-session module is unsafe if activated.** `modules/security.py` contains a hard-coded default PIN of `1234`, stores its SHA-256 hash in Streamlit session state, and uses a fast unsalted SHA-256 hash for PIN checks. It is not the same as the main encrypted private-vault implementation. No import/use of this module was identified in the reviewed main application path, but it must not be exposed or treated as a secure authentication boundary. Remove it or replace it with the main vault design before any future integration.
2. **Raw Supabase initialization exception is retained in a module global.** The main app assigns `str(exc)` to `supabase_error`. No display/use of that variable was found in the reviewed app source, so no current user-facing leak was confirmed; retaining provider exception details creates avoidable exposure risk if later logged or rendered.
3. **Secret hygiene is not proven by ignore rules.** A file may have been committed before being ignored, and this review did not exhaustively inspect every historical Git blob, forks, release artifacts, deployment logs, or hosting secrets. No claim is made that credentials have never been exposed.
4. **Environment configuration remains a deployment responsibility.** The repository does not establish who can read platform secrets, whether keys are scoped to least privilege, or whether any previously exposed key has been rotated.
5. **A secondary Gemini path reads secrets independently.** `modules/core.py` accesses `GEMINI_API_KEY` from Streamlit secrets/environment at call time. Ensure future configuration changes keep all AI paths on the same managed secret policy and do not introduce hard-coded fallback credentials.

### Recommended release work
- Remove or rewrite the legacy `modules/security.py` before it can be used; do not rely on its default PIN or SHA-256 check for privacy or access control.
- Replace stored raw provider exception text with a generic internal status and send only redacted diagnostics to controlled monitoring.
- If any credential is ever suspected to have entered Git history, logs, screenshots, or a public artifact, revoke/rotate it at the provider, then assess downstream access; deleting the current file alone is insufficient.
- Review provider keys for minimum permissions, separate development/production credentials, usage restrictions, and rotation ownership.
- Add automated secret scanning to pull-request CI and periodically scan the full Git history. Review findings privately and never paste secret values into issues or chat.

### Verification boundary
This review checked the current development-branch source and tracked tree, not every historical blob or external artifact. No actual secret values were reproduced. No provider credential was changed, revoked, or rotated, and no deployment configuration was accessed.

## Dependency and CI supply-chain follow-up — 23 December 2026

### Dependency inventory
- `requirements.txt` contains nine direct dependencies with lower bounds only; there is no committed lock/constraints file. Transitive dependencies are therefore resolved at install time and can change between deployments.
- No Dependabot configuration existed before this review.
- The existing GitHub Actions workflow installs dependencies and runs unit tests, but did not audit resolved packages for known vulnerabilities.
- Workflow permissions are explicitly `contents: read`, and the test job has a 15-minute timeout. Third-party actions are referenced by major tags (`actions/checkout@v4`, `actions/setup-python@v5`), not immutable commit SHAs.
- GitHub's Dependabot/code-scanning/secret-scanning alert API endpoints were not accessible through the repository fetch integration in this review. Alert status is therefore unknown, not clean.

### Material dependency risk
- The app imports Pillow and opens a user-uploaded image in the photo workflow (`Image.open(uploaded)` in `app.py`). This makes image parser security directly relevant.
- Pillow's published 13.0.0 security release fixes multiple serious image parsing issues affecting versions through 12.3.0. However, a separate Pillow advisory published 21 December 2026 reports an additional issue affecting versions through 13.0.0 and currently lists no patched version. Therefore, blindly pinning Pillow to 13.0.0 is not a complete security solution; the actual deployed version and the precise vulnerable code path must be established through a resolved dependency audit and usage review.
- A Streamlit advisory affects versions before 1.54.0 only when running on Windows. The repository's CI uses Ubuntu, and deployment OS was not verified; do not infer that the deployed service is affected or unaffected.

### Changes made
1. Added `pip-audit -r requirements.txt` to the CI workflow after dependency installation. This checks the resolved requirements against known vulnerability data. A finding should be triaged and fixed or narrowly documented; do not suppress advisories broadly.
2. Added weekly Dependabot updates for Python dependencies and GitHub Actions.

### Remaining risks / recommendations
- No lockfile means reproducibility and dependency review are limited. Introduce a tested lock/constraints workflow once the actual deployment platform and supported Python runtime are confirmed.
- Pin GitHub Actions to verified full commit SHAs, with update automation, before treating the workflow as hardened against tag movement.
- Confirm deployed Python package versions and operating system; CI's fresh resolution is not proof of the deployed environment.
- Review upload size, allowed formats, image frame handling, and resource limits around the photo workflow. Keep Pillow patched when a fixed version is available; avoid processing untrusted formats or paths not required by the feature.
- Review Dependabot and secret/code-scanning alerts in GitHub repository settings directly; this audit could not read those alert feeds.

### Verification boundary
The new dependency-audit step and Dependabot schedule were committed, but the new CI run was queued at the time of this note. No package versions were upgraded or pinned in this change. No deployment was modified.

## Untrusted image upload follow-up — 23 December 2026

### Findings before the fix
- Cute Studio accepted JPEG/JPG/PNG/WebP by extension and passed the uploaded object directly to `Image.open(uploaded).convert("RGB")`.
- No application-level byte-size or pixel-count check existed before decoding.
- The uploader relied on Streamlit's default upload limit (200 MB per file) and Pillow's default decompression-bomb threshold. The app did not treat Pillow's decompression-bomb warning as an error.
- The UI did not validate actual decoded format independently of the extension. The decoder's supported formats were broader than the UI's intended list.
- The image is used for synchronous filters, rendering, and PNG export; a large image can consume substantial memory/CPU even without persistence.

### Changes made
1. Added `modules/image_upload_security.py` with:
   - a 10 MB byte limit, checked before image decoding;
   - an explicit JPEG/PNG/WebP decoder allowlist;
   - a 20-megapixel ceiling checked before full pixel load;
   - decompression-bomb warnings converted to errors during decode;
   - format verification followed by a fresh decode;
   - EXIF orientation normalization and creation of a clean RGB pixel-only image, dropping user-supplied metadata.
2. Updated Cute Studio to use the safe loader and display validation errors without exposing parser exception details.
3. Set Streamlit's project upload ceiling to 10 MB in `.streamlit/config.toml` and clarified the limit in the uploader label.
4. Added regression tests for supported formats, malformed/empty files, disallowed GIF content, over-limit bytes, over-limit pixel dimensions, and metadata stripping.

### Evidence and remaining risks
- Pillow's official security guidance identifies untrusted image parsing as a primary attack surface and recommends byte/dimension limits, warning-as-error handling, format allowlists, metadata stripping, and isolation/resource limits. See Pillow security documentation: https://pillow.readthedocs.io/en/stable/handbook/security.html
- The upload path now has application-level checks, but Pillow parsing still occurs in the main Streamlit process. A separate sandboxed worker, OS/container memory and CPU limits, and request throttling are not established by this repository.
- Streamlit's extension/type filter is only a best-effort UI filter; the new decoder allowlist is the content-level control.
- This change covers Cute Studio's upload path. Any future upload feature must use the same safe loader or implement equivalent controls.
- A 20-megapixel image can still be expensive to filter/render. Consider a smaller ceiling or resize-to-working-resolution after measuring real use and visual quality.
- No files are persisted to an application-controlled upload directory by this workflow; output is generated in memory for download.

### Verification boundary
The new regression tests and CI dependency audit are running in GitHub Actions. Results must be checked against the latest commit before declaring success. No production deployment or live user file was accessed.

### Dependency audit result — Pillow advisory triage
- The first enforced `pip-audit` run (#519) failed and reported the resolved package `Pillow 13.0.0` against `CVE-2026-137940`; the unit-test step was skipped because the audit and tests were in one job.
- The advisory describes a crash in Pillow's `ImageMath` integer division/modulo path when processing a specially crafted mode-I image. It is not a generic crash for every call to `Image.open()`. The current Cute Studio path allowlists JPEG/PNG/WebP and does not call `ImageMath`; however, this does not remove the package-level advisory or establish that every code path in every dependency is unaffected.
- Upstream advisory and package indexes were inconsistent on whether a fixed release is available. The CI resolver still installed 13.0.0, and `pip-audit` reported no fix version. No unverified version pin was added.
- The workflow was adjusted so the dependency audit runs as a separate job. A failing audit will remain visible without preventing the unit-test job from running.
- Treat this as an open dependency advisory requiring re-check against the official Pillow release/advisory before production release. Do not suppress the finding merely to make CI green.

### Secondary Photo Studio upload path — 23 December 2026
- A second implementation exists at `modules/modules/modules/modules/modules/modules/modules/modules/photo_studio.py`. It independently exposed a file uploader and previously decoded the upload with `Image.open(uploaded)`, then normalized orientation and resized to a maximum dimension of 1800.
- Updated this implementation to call the shared `load_safe_photo()` validator before thumbnailing/filtering. Its existing generic processing error message remains in place.
- This closes the same unbounded decode path in the second implementation; both known Photo Studio upload handlers now use the shared 10 MB / 20 MP / JPEG-PNG-WebP validation.
- A repository-wide GitHub code-search request did not return usable results, so this review cannot certify that no further dynamically loaded or unindexed upload handlers exist. Continue manual module-by-module inspection before release.



## Image, voice, and session resource follow-up — 23 December 2026

A further static review examined both known image upload implementations, the active Ayna AI page, voice recording, chat history loading, and the secondary nested Ayna module.

### Confirmed safeguards
- Both known Photo Studio upload handlers now call the shared `load_safe_photo()` validator. The shared loader enforces a 10 MB byte ceiling, JPEG/PNG/WebP content allowlist, a 20-megapixel ceiling before pixel loading, decompression-bomb warning handling, EXIF orientation normalization, and metadata stripping.
- The Streamlit project upload ceiling is configured to 10 MB.
- The active Ayna text input sets `max_chars=4000`; response generation independently truncates the current prompt and each of the last eight history items to 4,000 characters and limits attached research context to 12,000 characters.
- The active voice flow checks the recording byte length against 10 MB before sending it to Gemini, reserves daily quota before transcription, and rejects transcripts longer than 4,000 characters.
- The Brain Puzzle currently receives a repository-controlled local image path from the app router; no user-controlled path input was identified in that call path.

### Findings and limitations
1. **Voice MIME type is forwarded without an explicit application allowlist.** The active voice flow passes `voice_input.type` (falling back to `audio/wav`) directly to the Gemini audio part. The 10 MB byte limit is present, but this source review did not verify a strict accepted MIME set or an independent media-container/signature check. Validate actual supported browser recording MIME values before adding a narrow allowlist; do not assume the filename or client-provided MIME alone proves file content.
2. **Persisted chat display history is unbounded.** The active Ayna page reloads and renders all messages in the selected conversation. Prompt construction is bounded to the most recent eight history items, but that does not bound database retrieval, Streamlit rendering, or session memory for a very long-lived conversation. Add pagination or a bounded recent-history view while retaining an explicit way to access older messages.
3. **A secondary nested Ayna module is not equivalently bounded.** `modules/modules/modules/modules/ayna_ai.py` uses `st.chat_input` without `max_chars`, appends every message in session state, and builds a prompt from the last 12 messages without per-message truncation. No import/reference to this nested module was identified in the inspected active app path. Treat it as inactive legacy code; do not wire it into navigation until input, history, response, and quota bounds are added and tested.
4. **No shared cross-session burst limiter was verified.** The active Ayna path has a daily account quota, but source review did not establish an infrastructure-backed per-account/per-client burst limiter shared across workers. Any future limiter must use authenticated identity and a trusted deployment boundary; do not trust arbitrary forwarded-IP headers or rely only on per-session counters.
5. **The 10 MB global upload ceiling is not a substitute for isolation.** Image decoding and audio handling occur in the main Streamlit process. This review does not establish OS/container memory limits, CPU quotas, process isolation, or infrastructure-level request throttling.

### CI verification
- Latest workflow run #531 on commit `46e1bdd4d9e0c91d4d1541b671d3aa44a2e58e6f`: Python unit-test job passed; dependency-audit job failed.
- The dependency audit resolved Pillow 13.0.0 and reported `CVE-2026-137940`, with no fix version listed in the audit output. This remains an open package-level finding. Do not suppress the audit or infer that the image allowlist eliminates the package advisory.
- The unit-test job result does not establish runtime upload safety, browser recording compatibility, or production resource isolation.

### Recommended next work
- Confirm the actual MIME types emitted by supported browsers for Streamlit audio input, then validate an explicit set and add regression tests for unsupported MIME values and malformed recordings.
- Bound Ayna conversation retrieval/rendering with pagination or a recent-message window, and test long histories without deleting the user's stored conversation.
- Remove the unused nested Ayna implementation or bring it under the same input/history/quota protections before activation.
- Establish deployment-level CPU/memory limits and a shared rate-limiting design before public high-volume use.
- Re-check the official Pillow advisory and fixed-release status before changing the dependency constraint.

### Verification boundary
This was a static repository review plus inspection of GitHub Actions results. No production runtime, browser/device recording, deployment resource limits, database contents, or external rate-limiting service was tested or changed. PR #5 remains open and draft; no merge or deployment was performed.


## Voice upload validation and bounded Ayna history — 23 December 2026

### Changes made
- Added `modules/audio_upload_security.py` to accept only WAV MIME declarations (`audio/wav` or `audio/x-wav`), verify the RIFF/WAVE file signature, reject empty/short data, and enforce the 10 MB recording limit before the recording is sent to Gemini.
- Updated the active Ayna voice flow to reject unsupported or malformed recordings before reserving daily quota or making an external AI request. The in-app recorder remains the intended recording source.
- Added regression tests for valid WAV signatures, MIME mismatch, spoofed MIME, empty/short recordings, and over-limit recordings.
- Bounded persisted Ayna conversation rendering to 50 messages per page. Added owner-scoped message counts, parameterized SQL `LIMIT`/`OFFSET`, and Older/Newer navigation. Older records remain in the database and can be reached through pagination; no conversation history is deleted.
- Added static regression tests for the page-size cap, parameterized pagination, owner scoping, and navigation controls.

### Verification and limitations
- GitHub Actions runs #533–#538 were triggered by the successive commits. The latest run #538 was queued at the time this note was written; do not treat the changes as CI-verified until the latest commit's unit-test job completes successfully.
- WAV validation checks declared MIME plus RIFF/WAVE header, not a full media decode. It reduces accidental/mismatched format handling but is not a sandbox against malformed WAV parser inputs at the AI provider.
- The 10 MB cap and 50-message page bound reduce application-level input/rendering pressure; they do not replace deployment CPU/memory isolation, shared rate limiting, or database query/index performance review.
- The secondary nested legacy Ayna module remains unmodified and should not be activated. The primary active route now has explicit input and history bounds.
- The Pillow `CVE-2026-137940` dependency audit finding remains unresolved; no dependency version was guessed or pinned to an unverified fix.

### Release boundary
PR #5 remains open and draft. No merge, deployment, credential rotation, or production database operation was performed.


## CI verification update — 24 December 2026

- GitHub Actions run #542 on commit `481f3f89509f032935ac54f21f25f24f4d0c4322` completed.
- Python unit tests: **485 tests passed** (`OK`).
- Dependency vulnerability audit: **failed**. It still reports Pillow 13.0.0 / `CVE-2026-137940`; the audit output lists no fix version.
- The unit-test pass confirms the repository test suite on this commit only. It does not override the failing dependency audit or substitute for runtime/browser/deployment verification.
- The official GitHub Advisory Database entry reviewed on 24 December 2026 identifies the issue as a moderate local-availability flaw in Pillow ImageMath integer division/modulo. The advisory still does not list a patched PyPI release. Do not infer a fixed version from third-party summaries or suppress the audit.
- The known active Photo Studio image paths use a JPEG/PNG/WebP allowlist and do not call Pillow ImageMath; this narrows exposure in those reviewed paths but does not clear the package-level finding.
- PR #5 remains open and draft. No merge or deployment was performed.


## Ayna history query performance — 24 December 2026

- Added SQLite index `idx_ai_messages_conversation_created_id` on `ai_messages(conversation_id, created_at DESC, id DESC)`.
- Aligned the paginated history ordering to `created_at DESC, id DESC` so the composite index matches the conversation filter and sort keys. The query continues to use parameterized `LIMIT ? OFFSET ?` and owner-scoped conversation access.
- Added a static regression test to keep the index definition and query ordering aligned.
- This is a schema initialization migration via `CREATE INDEX IF NOT EXISTS`; it does not delete or rewrite conversation records. Runtime query-plan/performance measurements against a production-sized database have not been performed.

## Pillow advisory re-check — 24 December 2026

- Re-checked the official GitHub Advisory Database entry `GHSA-rr9w-vmjp-9cg9`: affected versions are Pillow <= 13.0.0 and the advisory currently lists **no patched versions**.
- Pillow's upstream release tracking lists 13.1.0 as scheduled for 2 January 2027; as of this review date that release is in the future. Third-party CVE summaries that suggest a 13.1.0 fix are not sufficient evidence to pin a not-yet-released package.
- Keep the dependency audit finding open. Do not set a speculative `Pillow>=13.1.0` constraint before the release is available and the official advisory confirms the fix. Re-check the official advisory and upstream release after 2 January 2027.
- The advisory describes a local availability crash in ImageMath integer division/modulo on a crafted mode-I image. Reviewed active Photo Studio paths allowlist JPEG/PNG/WebP and do not invoke ImageMath, which narrows exposure in those paths but does not resolve the dependency finding.


## Legacy Ayna module and remaining request controls — 24 December 2026

- The nested legacy module `modules/modules/modules/modules/ayna_ai.py` is not part of the reviewed active app route. It has now also been hardened against accidental future activation: chat input is capped at 4,000 characters, session history at 50 messages, prompt history at the latest 8 messages with 4,000 characters each, and generated responses at 12,000 characters.
- Added static regression tests for those limits. This does not establish that the legacy module is safe to activate on its own: it still does not share the active Ayna account quota/reservation flow, and must remain out of navigation until its authentication, quota, and deployment controls are integrated.
- Active Ayna has an atomic per-account daily quota reservation, but no infrastructure-backed shared burst limiter was verified. Do not add a client-IP limiter based on untrusted forwarded headers or a per-Streamlit-session counter and call it a security boundary.
- The Ayna history query now has a matching composite SQLite index, but production-scale query plans and performance remain unmeasured.


## CI verification — run #549, 24 December 2026

- Commit under test: `0fbd2be349811ffb2767ba6a1f532f67ec74b7b9`.
- Python unit tests: **PASS — 489 tests** (`Ran 489 tests`, `OK`).
- Dependency vulnerability audit: **FAIL** — one known vulnerability remains: Pillow 13.0.0, `CVE-2026-137940`; the audit output lists no fix version.
- The 4 additional tests cover the Ayna history index/query alignment and legacy Ayna input/history/response bounds.
- This run verifies the changes through the documentation update commit. Later changes, if any, require their own CI verification.

## SQLite relationship integrity review — 24 December 2026

- Reviewed the initialized local SQLite schema and shared connection setup. configure_sqlite_connection enables and verifies PRAGMA foreign_keys = ON for connections that use the shared helper.
- The ai_conversations.user_id column is currently declared NOT NULL but has no declared foreign key to users(id). Consequently, SQLite does not enforce that each conversation owner exists, and deleting a user does not automatically cascade or reject deletion based on this relationship.
- ai_messages does declare foreign keys to both ai_conversations(id) and users(id). The missing parent relationship on ai_conversations is therefore a schema-integrity gap, not evidence that the existing owner-scoped Ayna read query is bypassable.
- audit_logs.user_id is nullable and also has no declared foreign key. This may be intentional for system-level audit events, but the retention and user-deletion policy should explicitly decide whether account-linked audit rows are retained, anonymized, or deleted.
- No automatic table rebuild or deletion was performed. Existing installations may contain orphaned rows, and a safe migration requires an orphan audit, an explicit retention decision for audit logs, and a tested migration/rollback plan before adding constraints or cascades.

## CI verification — run #552, 24 December 2026

- Commit under test: `b52b23a3fa4db3022f5a2f6a4a157c72cae071ef`.
- Python unit tests: **PASS — 490 tests** (`Ran 490 tests`; GitHub Actions job conclusion: success).
- Dependency vulnerability audit: **FAIL** — Pillow 13.0.0 / `CVE-2026-137940`; pip-audit reports no fix version.
- The test count includes the SQLite query-plan regression coverage added immediately before this run.
- The SQLite schema review remains source-level only. No deployed database file or production rows were available to run orphan checks, verify backups, or validate migration readiness.
- PR #5 remains open and draft. No migration, merge, or deployment was performed.

## Ayna message-to-owner relational integrity — 24 December 2026

- The initialized schema declares independent foreign keys from `ai_messages.conversation_id` to `ai_conversations.id` and from `ai_messages.user_id` to `users.id`.
- Those two constraints establish that both referenced rows exist, but do not establish that the message's `user_id` equals the owner in the referenced conversation's `user_id`.
- The active Ayna persistence helpers perform owner-scoped checks before saving and loading messages. This is an application-layer safeguard; a direct database write from another code path could still create a mismatched owner/conversation pair.
- A future schema-hardening migration could add a composite parent key on `ai_conversations(id, user_id)` and a composite foreign key from `ai_messages(conversation_id, user_id)` to that pair. This requires a table rebuild in SQLite, preflight checks for existing mismatches, preservation of indexes/triggers, a verified backup, and a tested rollback.
- No migration was applied. Existing production data was not available for mismatch counts. The current PR remains draft pending the dependency audit and remaining release checks.


## SQLite rebuild prototype and Pillow upstream fix status — 24 December 2026

- Added a disposable in-memory SQLite table-rebuild prototype test. It checks valid-row preservation, restoration of named indexes and triggers, rejection of cross-owner message inserts, and preservation of original tables when preflight fails.
- The prototype now checks `PRAGMA foreign_key_check` before committing the rebuild and restores/verifies `PRAGMA foreign_keys = ON` afterward. A separate test forces an index-restoration collision to verify transactional rollback of the DDL.
- This remains test-only code. It is not imported by the application and is not a production migration tool. Production migration still requires a verified backup, real-database preflight, explicit account/audit-log deletion policy, and an independently reviewed rollback plan.
- Rechecked the official Pillow advisory and upstream PR #10641 on 24 December 2026. The upstream code fix was merged into Pillow's main branch on 27 November 2026, but the GitHub Advisory Database still lists no patched PyPI version. Do not assume a merged upstream commit is an installable release; keep the dependency audit finding open until a published fixed release is confirmed.
- Reviewed the active Photo Studio upload path: it accepts JPEG, PNG, and WebP and uses the shared safe loader. No ImageMath use was found in the two inspected active Photo Studio modules. This narrows the reviewed path's exposure but does not clear the package-level advisory.
- The repository-wide dependency audit continues to fail on Pillow 13.0.0 / CVE-2026-137940. Do not suppress or ignore the finding merely to turn CI green.


## CI verification — run #563, 24 December 2026

- Commit under test: `79bbb0bf88f46def4952b1f8b77d9d028f8082bc`.
- Python unit tests: **PASS — 502 tests** (`Ran 502 tests`; job conclusion: success).
- Dependency vulnerability audit: **FAIL** — Pillow 13.0.0 / CVE-2026-137940 remains listed by pip-audit with no published fixed version in the advisory.
- The new SQLite rebuild fault-injection test denies restoration of the preserved index, then verifies that the original conversation/message tables and rows survive rollback and foreign-key enforcement is restored.
- The earlier failed test run #561 exposed a test-harness setup mistake; it was corrected and the new fault-injection test passes in run #563.
- This verifies code through commit `79bbb0b`. Documentation-only updates after that commit require their own CI run; no production migration, merge, or deployment occurred.


## Dependent-view preservation test — 24 December 2026

- Expanded the disposable rebuild test to include a view over `ai_messages`, a separate child table with a foreign key to `ai_messages`, and unrelated settings data.
- SQLite rejected the first expanded rebuild because the dependent view temporarily referenced a dropped table. The prototype now captures and drops views inside the transaction, rebuilds the tables, then restores the view SQL before running `PRAGMA foreign_key_check` and committing.
- CI run #566 on commit `371ffca876c943e33e65523a93672d29902dc329`: Python unit tests **PASS — 502 tests**. Dependency audit **FAIL** due to the existing Pillow 13.0.0 / CVE-2026-137940 advisory.
- Added an explicit assertion that the child table's inbound foreign key still targets the final `ai_messages` table (not a temporary rebuild name) after the rename sequence. CI run #574 is pending for this regression check.
- This test-only prototype demonstrates handling for the tested view and child-table dependency; it does not prove coverage of every possible SQLite schema object or production database. Inventory all production views, triggers, indexes, and inbound foreign keys before any real migration.


## External trigger and nested-view coverage — 24 December 2026

- Added a nested view and a trigger attached to a separate child table; the external trigger queries `ai_messages`.
- The first external-trigger test exposed another SQLite rebuild edge case: dropping a referenced table can make an otherwise surviving trigger unusable. The disposable prototype now snapshots all trigger definitions, drops them within the transaction, and restores them after the rebuilt tables and views.
- Corrected the test sequence to independently verify the restored trigger on both the rebuilt message table and the separate child table.
- CI run #570 on commit `1033a00ad60cde9389b84fe806b1f57b9b59185b`: Python unit tests **PASS — 502 tests**. Dependency audit **FAIL** due to the previously documented Pillow advisory.
- This remains a test-only proof against a synthetic schema. It is not a production migration and does not establish that every live schema dependency has been discovered.


## Transaction-boundary hardening — 24 December 2026

- Removed the prototype's unconditional `connection.commit()`. It could commit unrelated caller work before the migration began.
- The prototype now refuses to run when the connection already has an active transaction, and tests that the caller's pending write remains uncommitted and can be rolled back by the caller.
- It requires SQLite foreign-key enforcement to be enabled before migration; it no longer silently changes a caller's disabled setting to enabled.
- Uses `BEGIN IMMEDIATE` so the write transaction is acquired before preflight and schema changes.
- CI run #572 on commit `b27fdf6182e90480dd5b10cc833da9851a89a207`: Python unit tests **PASS — 504 tests**. Dependency audit **FAIL** (Pillow advisory remains unresolved).
- Still a disposable test prototype only; no production database was opened or modified.


## Inbound foreign-key and legacy rename-mode checks — 24 December 2026

- Added an assertion that the existing `message_notes.message_id` foreign key still targets the final `ai_messages` table after the rebuild and rename sequence.
- CI run #574 (test commit `a20a555`) and run #575 (documentation commit `830b39e`): Python unit tests **PASS — 504 tests** in both runs.
- Both dependency-audit jobs **FAIL** on Pillow 13.0.0 / CVE-2026-137940.
- Added a further test that repeats the rebuild with `PRAGMA legacy_alter_table = ON`, checks the inbound foreign-key target, verifies the pragma is preserved, and runs `PRAGMA foreign_key_check`. CI verification for this additional test is pending.
- Tests use the CI-provided SQLite runtime only; compatibility with older SQLite releases and the deployed application's actual SQLite runtime remains unverified.


- Follow-up CI exposed that toggling `legacy_alter_table` alone was insufficient on the runner: the composite child FK still referenced `ai_conversations_new`. The disposable prototype now declares the replacement child FK against the intended final parent name `ai_conversations` from the outset, rather than the temporary parent name. This avoids relying on SQLite's rename-rewrite behavior. The new commit's CI is pending; no production migration is authorized or implemented.


- Added a disposable file-backed SQLite lock-contention test. A second connection holds `BEGIN IMMEDIATE`; the rebuild must fail without altering the original tables and must restore the contender connection's foreign-key and legacy-alter-table pragma values. CI verification pending.
- The prototype currently captures schema objects from the main `sqlite_master` catalog. TEMP-schema views/triggers and attached-database dependencies are not covered; this remains a documented limitation and must be checked before any production migration design.


## SQLite lock-contention test result — 24 December 2026

- CI run #584 on commit `a0016db`: Python unit tests **PASS — 506 tests**.
- The file-backed contention test now explicitly enables foreign-key enforcement on the contender connection (new SQLite connections default to it being OFF). With a second connection holding `BEGIN IMMEDIATE`, the rebuild raises the expected lock error, leaves the existing conversation row intact, and restores the contender's pragma values.
- Dependency audit remains **FAIL** on Pillow 13.0.0 / CVE-2026-137940. No patched version is reported by the current audit output.
- Run #584 validates only the CI runner's SQLite build. TEMP-schema and attached-database dependencies, older SQLite runtimes, and the deployed database remain unverified.


## SQLite unsupported dependency fail-closed checks — 24 December 2026

- The disposable rebuild prototype now refuses to run when the connection has any attached database other than `main`, or any TEMP-schema trigger/view. The prototype snapshots and restores main-schema triggers and views only; silently proceeding with other schemas would leave dependencies outside its preservation model.
- Added tests asserting both refusal paths occur before schema/data mutation and preserve the connection's foreign-key setting.
- CI for commit `99d1a10` is pending. This is a test-only prototype guard, not a production migration or a claim that TEMP/attached-schema migration is supported.


## CI follow-up — 24 December 2026

- Run #586 on `99d1a10`: **508 Python tests passed**. This verifies the TEMP-trigger and attached-database refusal checks.
- Added a separate TEMP-view refusal test in commit `351f5a8`, so both TEMP object types are explicitly exercised. CI for this latest commit is pending.
- Dependency audit remains blocked by Pillow 13.0.0 / CVE-2026-137940.

## CI verification correction — 24 December 2026

- Run #586 on `99d1a10`: **508 Python tests passed**; the TEMP-trigger and attached-database refusal tests were included.
- Runs #588 (`351f5a8`) and #589 (`d78b177`): **509 Python tests passed** in each Python unit-test job. Run #588 includes the separate TEMP-view refusal test; #589 records the updated coverage in the review documentation.
- Both workflow runs are marked failed overall because the separate dependency-audit job reports Pillow 13.0.0 / CVE-2026-137940. The unit-test jobs themselves succeeded.
- No dependency exception was added, and no unverified Pillow version was selected. The audit finding remains open.

## Pillow advisory and latest CI — 24 December 2026

- Run #590 for commit `820fdf6`: Python unit-test job **passed**; dependency vulnerability audit **failed** on Pillow 13.0.0 / CVE-2026-137940. The workflow's overall conclusion is failure because the audit is a separate required job.
- Focused source inspection of `modules/image_upload_security.py`, the main `app.py` import/upload path, and `requirements.txt` found no `ImageMath` use in those inspected paths. The shared upload validator accepts only JPEG, PNG, and WebP, applies a 10 MB/20 MP limit, verifies and decodes the image, and emits a fresh RGB image. TIFF is not in that upload allowlist.
- This narrows the apparent exposure of the reviewed upload path but does **not** remediate the package advisory or establish that no other code/dependency path can invoke the affected Pillow functionality. Pillow remains an open dependency-audit finding. No speculative version pin, audit suppression, or production change was made.

## CI verification — Run #591 — 24 December 2026

- Run #591 on commit `43e4dec0069672e0fe8fadaa25a0d9d61ba2f750`: Python unit-test job **PASS — 509 tests**.
- The separate dependency vulnerability audit **FAILS**: `pip-audit -r requirements.txt` reports Pillow 13.0.0 / CVE-2026-137940, with no fix version listed in the audit output.
- The overall workflow therefore remains failed. This run confirms the unit-test suite after the preceding documentation and scoped Pillow-exposure review; it does not resolve the dependency finding.
- No speculative dependency pin, audit suppression, merge, deployment, or production database change was made.

## CI verification — Run #592 — 24 December 2026

- Run #592 on commit `ef8ea87d4d9a0532d4ef5cea12ee4b2f9f6d9dd2`: Python unit-test job **PASS — 509 tests**.
- Dependency vulnerability audit **FAILS** on Pillow 13.0.0 / CVE-2026-137940; `pip-audit` reports no fix version.
- Rechecked the GitHub-reviewed advisory on 24 December: affected versions are `<=13.0.0` and its **Patched versions** field is `None`. Some secondary trackers describe a pre-13.1.0 affected range, but that does not establish an available patched PyPI release; do not pin 13.1.0 without confirmation from the package advisory/release and a clean audit.
- Workflow overall remains failed because the audit job is separate. No speculative version pin, audit suppression, merge, deployment, or production database change was made.

## CI verification — Run #593 — 24 December 2026

- Run #593 on commit `78beffbe714c85abf62053e8eab7e50e7e6f45b7`: Python unit-test job **PASS — 509 tests**.
- Dependency vulnerability audit **FAILS** on Pillow 13.0.0 / CVE-2026-137940. The overall workflow remains failed.
- Rechecked the current GitHub-reviewed advisory (GHSA-rr9w-vmjp-9cg9): affected versions are `<=13.0.0`; the advisory's patched-version field is **None**. The older duplicate advisory is withdrawn. A secondary CVE tracker carries a conflicting historical affected-range statement, so it is not used to select a PyPI version.
- No speculative Pillow pin, audit suppression, merge, deployment, or production database change was made. The next safe action is to wait for an authoritative PyPI/Pillow release and confirm the installed version with a clean `pip-audit`.

## Legacy Private Ask Ayna module — static review — 24 December 2026

Reviewed `modules/security.py` after the main upload and account-security checks.

- The module defines a built-in default PIN of `1234`, stores a plain SHA-256 digest without a salt, and permits a new PIN as short as four characters.
- The inspected unlock flow has no persistent or shared failed-attempt limiter. Chat history is held in Streamlit session state rather than a durable, owner-bound store.
- The inspected `app.py` contains no import or call to `modules.security`, `security_screen`, or `security.render`. This suggests the module is a legacy/unwired path in the main app, but does not prove it is unused by every deployment or external entry point.
- **Disposition:** do not connect this module to the active app as-is. If it is retained, replace the default credential with an explicit user-configured secret, use a suitable password/PIN KDF and server-side attempt throttling, and define the privacy/session lifecycle before integration. Add dedicated tests first. No behavior was changed in this pass.

## CI verification — Run #594 — 24 December 2026

- Run #594 on commit `e3f24a38a7f061199db238838cddb2c27466d17c`: Python unit-test job **PASS — 509 tests**.
- Dependency vulnerability audit **FAILS**: `pip-audit` reports Pillow 13.0.0 / CVE-2026-137940. The overall workflow remains failed.
- The current GitHub-reviewed advisory still lists affected versions `<=13.0.0` and no patched version. Do not select a speculative version based on conflicting secondary tracker metadata.
- No speculative Pillow pin, audit suppression, merge, deployment, or production database change was made.

## CI verification — Run #595 — 24 December 2026

- Run #595 on commit `752a89cb02c1477b607db65360c1dc377ee09e09`: Python unit-test job **PASS — 509 tests**.
- Dependency vulnerability audit **FAILS**: `pip-audit` reports Pillow 13.0.0 / CVE-2026-137940. Overall workflow remains failed.
- Rechecked the GitHub-reviewed advisory and OSV record on 24 December. GitHub/OSV identify Pillow versions `<=13.0.0` as affected; GitHub's patched-version field remains empty. A separate CVE mirror suggests 13.1.0, but this conflicts with the reviewed advisory and is not sufficient evidence of an available patched release. Do not pin 13.1.0 without verifying the official package release and a clean audit.
- The issue is specifically ImageMath integer divide/modulo on a mode-`I` image; reviewed app upload code currently accepts JPEG/PNG/WebP and normalizes decoded images. This narrows the reviewed upload-path exposure but does not remove the dependency advisory.
- No speculative Pillow pin, audit suppression, merge, deployment, or production database change was made.

## Main account login — static review — 24 December 2026

Reviewed `authenticate_user()`, the login UI path in `page_account()`, and `tests/test_account_authentication_identity.py`.

- Password storage uses PBKDF2-HMAC-SHA256 with 310,000 iterations and a random 32-byte salt; verification uses `hmac.compare_digest`. Unknown or ambiguous identifiers also incur a dummy PBKDF2 verification, and inactive accounts are password-verified before rejection.
- Identity matching is case-normalized and ambiguous matches are rejected. Existing tests cover these identity/timing safeguards.
- No persistent login-failure counter, per-account lockout, or request-rate limiter was found in the inspected authentication path or its account-authentication tests. The existing `journal_vault_attempts` lockout protects a separate private-vault PIN flow and is not wired into account login.
- **Risk:** repeated password guesses may be attempted against an account without an application-level throttling control. PBKDF2 increases the cost per guess but is not a rate limiter.
- **Recommended remediation:** add a durable, atomic login-attempt throttle with bounded exponential cooldown and a separate IP/request-level control at the hosting edge; use generic failure responses, avoid permanent account lockout as a denial-of-service vector, and test concurrency, cooldown expiry, unknown identifiers, and database failure behavior. Do not reuse the journal-vault table without a separate design.
- No login behavior was changed in this review.

## CI verification — Run #596 — 24 December 2026

- Run #596 on commit `994306bf4ebf877b8525872098c2d5a5b2f821c1`: Python unit-test job **PASS — 509 tests**.
- Dependency vulnerability audit **FAILS**: `pip-audit` reports Pillow 13.0.0 / CVE-2026-137940. Overall workflow remains failed.
- Rechecked GitHub's reviewed advisory and OSV on 24 December. GitHub's advisory describes the ImageMath crash condition and currently does not publish a patched version; Debian's source tracker still marks its available Pillow packages vulnerable/unfixed. A Debian page describes the upstream affected range as pre-13.1.0, but that is not confirmation that a fixed PyPI release is available or that this repository's audit will pass. Keep the dependency finding open until a release and clean audit are verified.
- No speculative Pillow pin, audit suppression, merge, deployment, or production database change was made.

## Staff Workspace authorization — static review — 24 December 2026

Reviewed the active staff helpers in `app.py`, the nested legacy `staff_workspace.py` draft, and the staff permission/read/mutation tests.

- Active `get_staff_record()` derives staff status from joined database records and requires both an active staff assignment and an active user account. `staff_has_permission()` derives role permissions from that database-backed record; unknown roles fail closed.
- Staff task reads bind the requested identity to the authenticated session. Admin task reads are broader by design; non-admin reads are scoped to `assigned_to = user_id`. Task updates re-check the active database role and constrain non-admin updates to tasks assigned to the actor.
- Staff role changes are owner-gated. Staff mutations use `BEGIN IMMEDIATE`, re-check active actor preconditions inside the transaction, and write audit events transactionally.
- The deeply nested `staff_workspace.py` remains a clearly labelled draft with session-only task/project data and explicitly warns that real authentication and server-side role permissions are not connected. Do not wire it into the active route as-is.
- **Information-disclosure issue:** `_execute_staff_change_with_audit()` renders the raw SQLite exception text to the Streamlit user via `st.error(f"Research project operation failed: {exc}")`. Database exceptions can reveal internal table/query details. Replace the user-facing message with a generic failure and send diagnostic detail only to a protected server-side log with appropriate redaction. This is a code-level finding; no exploit or production access was performed.
- No staff authorization behavior was changed in this review.

## CI verification — Run #597 — 24 December 2026

- Run #597 on commit `9b5b6f551911d2a7d9aeb70173af50566a152a50`: Python unit-test job **PASS — 509 tests**.
- Dependency vulnerability audit **FAILS**: `pip-audit` reports Pillow 13.0.0 / CVE-2026-137940. Overall workflow remains failed.
- No Pillow version pin, audit suppression, merge, deployment, or production database change was made.

## Staff error-message remediation — 24 December 2026

- Updated `_execute_staff_change_with_audit()` so database exceptions are no longer interpolated into the Streamlit user-facing error. The UI now displays a generic support message.
- Updated both SQLite transaction regression suites to assert the exact generic message on audit-write failure, preventing raw SQLite trigger/table details from leaking into the UI.
- The original exception remains caught and is not rendered to the user. A protected server-side diagnostic logging design has not yet been added; do not assume detailed diagnostics are retained.
- CI for this remediation is pending on the latest branch commit. No merge, deployment, or production database change was made.


## CI verification — Run #603 — 24 December 2026

- Run #603 on latest commit `334dd0928304a6b300f97c6c7da5212bd6154c2f`: Python unit-test job **PASS — 509 tests**.
- The staff database-error redaction change and its updated regression assertion are included in this tested commit.
- Dependency vulnerability audit **FAILS**: `pip-audit` still reports Pillow 13.0.0 / CVE-2026-137940 with no fix version listed.
- The overall workflow remains failed. No speculative Pillow pin, audit suppression, merge, deployment, or production database change was made.


## Active app exception-message review — 24 December 2026

A follow-up scan of active `app.py` exception handlers found two additional user-facing disclosure paths:

- `search_europe_pmc()` displayed the raw external API exception. Replaced it with a generic temporary-unavailability message and added regression tests in `tests/test_research_search_error_redaction.py`.
- `neurolens_render_current_page()` displayed raw exception details in a technical-details expander and retained truncated raw exception text in session state / the session health log. Removed the user-facing technical details and raw session copies; the page now shows generic support guidance. Added regression tests in `tests/test_page_error_redaction.py`.
- A follow-up scan found no other raw exception interpolation in active `app.py` error/warning/exception/code/write calls. The remaining `st.error(str(exc))` in Photo Studio is a controlled `ValueError` from `load_safe_photo()`, whose messages are fixed validation text rather than raw decoder exceptions.
- Run #606, which includes the research-search redaction and its tests, passed **511 Python tests**. The page-level redaction and its new tests are on later commits; their CI verification is pending.
- No detailed exception logging was added. Raw diagnostics are therefore not retained by these two paths; a protected server-side logging design remains separate follow-up work. No merge, deployment, or production data change was made.


## CI verification — Run #608 — 24 December 2026

- Run #608 on commit `a5528c81b261c636fd41ee34ad2f911ac3b1e12c`: Python unit-test job **PASS — 513 tests**.
- This run includes the Research Library API exception-redaction tests and the page-level exception-redaction tests.
- Dependency vulnerability audit **FAILS** on Pillow 13.0.0 / CVE-2026-137940; no fix version is listed. Overall workflow remains failed.
- The later documentation-only commit records this result; the current branch head will receive its own CI run.
- No speculative Pillow pin, audit suppression, merge, deployment, or production database change was made.


## CI verification — Runs #609 and #610 — 24 December 2026

- Run #609 (documentation commit) and Run #610 (commit `702de957df28a27ed1d8eb03225fc93db1f8ceae`) both completed.
- Python unit-test jobs **PASS** in both runs; Run #610 reports **513 tests passed**.
- Dependency vulnerability audit **FAILS** in both runs on Pillow 13.0.0 / CVE-2026-137940. The audit output lists no fix version. Overall workflow remains failed.
- The current PR branch remains open as a draft; it is not merged or deployed.

## Supabase initialization exception retention — 25 December 2026

- Static review found that the optional Supabase client initialization handler stored `str(exc)` in a module-global `supabase_error` variable. A repository-wide search of active `app.py` found no reads of that variable, so the raw provider exception was not needed by the current UI path.
- Replaced the retained raw exception text with the fixed generic value `Supabase initialization failed.`; no credentials, request data, or provider details are stored there.
- Added AST regression tests asserting that the handler stores only the fixed message and that the variable is not read/rendered/logged.
- The change is committed to the draft PR branch. CI for this new commit is pending; no claim of test success is made yet.
- This does not add protected server-side diagnostic logging. No production database, merge, or deployment action was performed.


## CI verification — Run #612 — 25 December 2026

- Run #612 on commit `06bf2a582cc211ad4b6d3c7a2bba6c29e5ab1dae`: Python unit-test job **PASS — 515 tests**. This includes the two new Supabase initialization exception-redaction tests.
- Dependency vulnerability audit **FAILS**: `pip-audit` reports Pillow 13.0.0 / CVE-2026-137940; no fix version is listed in the audit output.
- Run #611's dependency audit also failed; its Python test job was still in progress at the time of this review. Run #613, on the documentation commit, was still in progress.
- Overall CI remains failed because of the dependency audit. No merge or deployment was performed.

## Account-login throttling — storage and deployment prerequisite review — 25 December 2026

- The active account authentication path reads user records from the local SQLite database at `APP_DIR / "neurolens_data.db"`; it does not use the optional Supabase client for login.
- The repository contains no deployment manifest or documented persistent-volume guarantee for that SQLite file. Therefore, a limiter stored only in this local file could lose its counters on restart/redeploy or be inconsistent across multiple app replicas, depending on the actual host.
- A per-account lockout alone can also be abused to deny service to a victim by deliberately triggering the cooldown. It should not be introduced as a permanent account lockout or as the sole abuse control.
- **Implementation is deliberately deferred pending a verified shared, durable rate-limit store and hosting-edge request/IP throttling.** Preferred design: an atomic shared counter keyed by a privacy-preserving account identifier plus edge-level IP/request limits; short bounded cooldowns, generic responses, and no permanent lockout. The exact storage and trusted client-IP source must match the real deployment platform.
- No login behavior, account schema, or production database was changed in this review.


## Owner Control Center authorization regression coverage — 25 December 2026

- Reviewed `is_neurolens_owner()`: it requires a dictionary user, a configured owner email matching the session user's email, matching session/user IDs, and a live database row confirming that the same user is active. Database failures fail closed; the connection is closed in the `finally` path.
- Reviewed `page_owner_control_center()`: owner-only data rendering is behind the `is_neurolens_owner()` check.
- Added six focused regression tests for missing identity, email mismatch, session ID mismatch, inactive/missing DB row, database failure, and valid active owner access.
- New test file: `tests/test_owner_access_control.py`. CI Run #615 is queued; test status is not yet verified.
- No authorization behavior or production data was changed.


## CI verification and account-deletion error redaction — 25 December 2026

- GitHub Actions Run #616 on commit `6fb7614`: Python unit tests passed, **521 tests**. The dependency audit failed separately on `pillow 13.0.0 / CVE-2026-137940`; no fix version was reported.
- Reviewed the main-app account export: it uses a fixed table/column allowlist, scopes each table query by the supplied account ID, excludes password hashes/salts, and explicitly limits its notice to the main app database. Several separate feature tables (including recovery, ebook, and vault tables) are not part of this export; do not describe it as a complete cross-module export.
- Found that the main-app deletion request UI allowed exceptions from request initialization, status lookup, cancellation, and submission to propagate to Streamlit. The service deliberately rolls back and re-raises transactional errors, but the UI did not consistently translate those failures into safe messages.
- Updated `render_main_account_deletion()` to catch failures at the UI boundary and display fixed generic messages; service transaction behavior remains unchanged.
- Added `tests/test_main_account_deletion_error_redaction.py` with AST checks for protected operations and fixed UI error messages. CI for the new commit is pending.
- No account deletion was executed, no user data was changed, and no PR merge/deployment occurred.


## Session revalidation failure handling — 25 December 2026

- Reviewed `current_user()`, `require_login()`, login/logout transitions, account-scoped session cleanup, and owner-control-center authorization.
- The main app revalidates active account status before returning the current user and clears account-scoped session data when the account is inactive. Login and logout both clear account-scoped state; logout cleanup is not blocked by audit-log failure.
- Found that `is_main_account_active()` allowed database connection/query exceptions to propagate. Since `require_login()` uses this check as an authorization gate, a database outage could interrupt page execution instead of consistently failing closed.
- Updated the status check to return `False` on connection/query failure and safely close any acquired connection. The existing `require_login()` path then clears the authenticated session and account-scoped state and reruns to the login flow.
- Added tests for connection-acquisition failure and query failure/connection cleanup. CI has not yet verified these changes.
- This favors availability loss over retaining an unverified authenticated session during database failure. No production data or deployment settings were changed.


## Private-vault database lookup failure handling — 25 December 2026

- Run #623 verified the corrected account-deletion error-redaction test: **526 Python tests passed**. Dependency audit remained failed on `pillow 13.0.0 / CVE-2026-137940`.
- Reviewed private-vault PIN unlock and recovery paths. The persistent lockout helpers use per-user rows, serialized `BEGIN IMMEDIATE` updates, a five-failure/five-minute cooldown, and fail-closed behavior when lockout state cannot be read or written. Existing tests cover per-user isolation, concurrent increments, expiry, reset, and database connection failure.
- Found that the vault credential lookup itself used `db_fetch_one()`, whose connection/query errors propagate. This could interrupt unlock/recovery rather than return a controlled message.
- Added fixed generic exception handling around both PIN-unlock and recovery-code vault lookups. No exception text is exposed; no failed-guess counter is changed when the credential store itself is unavailable.
- Added `tests/test_private_vault_lookup_error_handling.py` to assert both lookup paths are protected and use generic messages. CI for this change is pending.
- No PIN, recovery credential, vault contents, production database, or deployment settings were changed.


- Extended the same safe lookup boundary to vault creation's existing-vault check. All three credential-table lookup paths (create, PIN unlock, recovery) now return fixed generic errors on database lookup exceptions; regression coverage includes all three. Latest CI for commit `9b1f6051` passed its Python suite; the dependency audit remains blocked by the known Pillow advisory. The additional creation-path change and expanded test are awaiting CI.


- Private-journal ownership review: the read query is scoped by the authenticated `user_id`; deletion uses both entry ID and authenticated `user_id`, and the existing integration-style SQLite test confirms one account cannot delete another account's entry. Added a regression test using two account records to verify reads return only the current account's entries. Save/delete plus audit writes remain transactionally coupled. No separate journal-entry update operation exists in the reviewed active helper/page path.
- CI: commit `89795a5f` passed the Python unit-test job; the overall workflow still fails the dependency audit for the previously documented Pillow advisory. The added read-isolation test is awaiting CI.


- CI confirmation after the journal read-isolation regression test: commit `0f91e37e` passed all 529 Python unit tests. The workflow remains red only because `pip-audit` reports Pillow 13.0.0 / CVE-2026-137940 with no fix version listed in the audit output. The audit failure is not a Python test failure.


### Main account export snapshot and schema compatibility — 2026-12-25

The main account export now opens an explicit SQLite read transaction before reading the account row and each allowlisted table, then commits after serialization. This keeps the export sections on one read snapshot rather than mixing values observed at different points while concurrent writes occur. The per-table query no longer orders by the implicit `rowid`, allowing compatible allowlisted tables declared `WITHOUT ROWID` to be exported. A regression fixture now includes a `user_settings` table declared `WITHOUT ROWID` and asserts its account-scoped record is present. This is a focused source/test change; CI for the new commit is pending. The export remains limited to its existing explicit table/column allowlist and does not include vault secrets, Recovery Space, ebooks, billing, consent, or external-provider data.

## Account deletion retention and main-schema dependency review

The account-deletion request workflow remains request/cancel/review only; it does not execute account deletion. The deletion-request row references `users(id)` with `ON DELETE CASCADE`, while `main_account_deletion_audit` deliberately has no user/request foreign key and uses triggers to reject UPDATE and DELETE. This permits its minimal event history to survive deletion of the associated request/account, subject to the database file's own retention and backup lifecycle.

Important test-scope limitation: the deletion unit-test fixture creates only a minimal `users` table plus the deletion workflow tables. Its cascade test proves that the request row cascades and the append-only audit rows remain in that isolated schema; it does not prove that deleting a user from the full application database succeeds.

The main application schema currently declares user foreign keys from `user_settings`, `ai_messages`, `challenge_results`, `journal_entries`, `research_bookmarks`, `appointment_requests`, `ai_usage_daily`, and `ai_usage_reservations` without `ON DELETE CASCADE` (default NO ACTION). A direct user-row deletion is therefore normally blocked while such dependent records exist. `ai_conversations` has no declared user foreign key, and `audit_logs` has no user foreign key, so their ownership/retention behavior is not enforced by those relationships. Shared SQLite connection configuration enables and verifies foreign-key enforcement.

No account deletion executor was found in the reviewed `app.py` paths; the account UI submits/cancels requests and the owner control center records a retention-review acknowledgement only. Do not introduce bulk cascade deletion until a documented retention schedule, legal/financial record exceptions, backup treatment, separate-module/provider inventory, and a tested export/erase workflow are approved. The current audit trail is append-only at the SQL trigger level, but that is not a complete retention policy and does not protect against privileged schema/file replacement.
