# Legacy Private Vault Security Review

Status: staging-only hardening is partially integrated. Account-keyed PIN/recovery lockout is wired to the legacy app's local SQLite database; persistence across hosted restarts remains unverified.

Scope: review and incremental changes to `app.py` on `neurolens-staging-preview`, especially the existing Private Journal vault functions. This document distinguishes implemented staging changes, isolated tested helpers, and remaining release blockers. It does not describe or certify the production deployment.

## Findings

### Staging implementation: account-keyed PIN and recovery lockout

`initialize_private_journal()` creates the `private_vault_lockouts` table in the same local SQLite database as the legacy vault. PIN verification and failure recording now run inside `verify_private_vault_pin_attempt()`; recovery-code verification, failure recording, PIN rotation, and counter reset run inside `verify_and_recover_private_vault_pin()`. Both use `BEGIN IMMEDIATE` and a parameterized upsert, so concurrent PIN and recovery attempts for the same account are serialized against the shared five-failure / five-minute lockout.

A successful PIN unlock clears the counter in the same transaction before exposing the master key. Successful recovery rotates the PIN material and deletes the account's lockout row in the same transaction. If the reset fails, the PIN update is rolled back. Runtime tests cover concurrent wrong PIN and recovery-code attempts, blocking correct credentials during lockout, shared PIN/recovery attempts, successful reset, and transactional rollback on reset failure.

Important limitation: the active database is `APP_DIR / "neurolens_data.db"`. The lockout survives new app sessions only while this file is retained. Hosted restart persistence, backups, and restore behavior have not been verified. Do not describe the current staging SQLite file as durable production storage.

The separate `SqliteLegacyPrivateLockAttemptStore` remains an isolated helper and is not the active app path.

### Resolved staging hardening: database errors are sanitized

The reviewed vault-creation path and selected database/Supabase/Europe PMC integration failures now return generic user-facing messages rather than raw exception text. Targeted regression tests cover these paths. Detailed diagnostics must remain in appropriately protected server logs.

### Integration and release boundary

- Do not connect the isolated helper to the live application until the legacy account identity, trusted database connection, transaction behavior, and failure/recovery paths have dedicated tests.
- Keep the existing user data and vault records intact; any future migration must be explicit, reviewed, and backward-compatible.
- The Owner/Staff interfaces must not gain access to private journal content or PIN/recovery secrets.
- The current SQLite-backed lockout is account-keyed and shared across PIN/recovery attempts, but hosted restart durability is not established until the deployment storage is verified.
- This review does not establish that the live deployment has changed. The production `main` branch and live app remain untouched.


### Resolved staging hardening: recovery revokes prior account sessions

Successful recovery-code PIN rotation now increments the account's authoritative `users.session_generation` in the same SQLite transaction as the new PIN material and lockout reset. If the account generation cannot be updated exactly once, the entire recovery transaction rolls back. Existing browser sessions—including previously unlocked private-vault sessions—fail the normal `require_login()` generation check on their next protected request and are cleared. The recovery operation itself does not immediately reach into other browser processes; revocation takes effect at their next protected request. Runtime regression coverage verifies that successful recovery increments the generation exactly once.

### Resolved staging hardening: inclusive inactivity expiry

The legacy `private_session_active()` path now uses `modules.legacy_private_session.private_session_expired()` and expires the private session at the configured ten-minute boundary (`elapsed >= timeout`). Timeout validation fails closed; clock rollback also expires the session. The app clears the in-memory master key and private-session bindings when expiry is detected.

`tests/test_legacy_private_session.py` covers just-before, exact, and after the ten-minute boundary, clock rollback, and invalid values. `tests/test_legacy_private_vault_runtime.py` additionally covers lock-path cleanup, including removal of the master key and account/session bindings. These focused tests do not replace a full deployed Streamlit runtime test.

No separate decrypted-journal session-state cache was found in the reviewed paths; this does not replace a broader plaintext-lifecycle review.

### Confirmed login and logout integration points

A focused inspection of `page_account()` identified the successful login and logout integration points. The staging login branch now rotates a random authentication-session reference after successful authentication; logout clears it along with the private session. This is an initial same-Streamlit-session binding, not a durable cross-device session registry.

### Initial legacy login-session binding added on staging

The staging `app.py` now imports `new_auth_session_id()`. After successful password authentication, it clears any prior private unlock, creates a fresh unpredictable reference, and stores it in Streamlit server-side session state. Logout clears the private key/session binding and removes that authentication-session reference. `unlock_private_vault()` refuses to unlock if the reference is missing or malformed, and a successful unlock binds the private session to both the account ID and current authentication-session reference. `private_session_active()` invalidates the unlock if that reference changes; `clear_private_session()` removes the private binding.

Commits: `88ad628b590115e60cc549f61e7688e702e9bf04` and `522d880e0e9701ef38335a983eaf86a371017b3b`.

Scope limitation at the time of those commits: this began as same-Streamlit-session binding. Subsequent staging work added account-level `session_generation` revocation on password change and protected-page revalidation, so other sessions are rejected on their next protected access. This still is not a separate durable cross-device session registry, and durable PIN-attempt integration remains unconnected. Regression tests cover the current router fail-closed behavior and session revocation.

### High priority: legacy authentication has no stable session reference for vault binding

The staging legacy account flow now creates a fresh server-side Streamlit session reference on successful login and clears it on logout. Vault unlock is bound to that reference as well as the account ID. This detects a changed or missing reference within the active Streamlit session, but is not yet a persistent cross-device session registry or authoritative server-side revocation mechanism.

Remaining remediation:
- Add focused runtime tests for legacy login rotation, logout invalidation, missing-reference denial, and account switching.
- Add an authoritative server-side session registry/generation if cross-device revocation or password-reset invalidation is required.
- Integrate the persistent PIN-attempt store separately, with concurrency and fresh-session tests.

### Privacy surface review: Owner/Staff and progress views

A read-only inspection found:
- The Owner Control Center's displayed metric tables do not include `journal_vault` or `journal_entries`; the Owner UI explicitly states that private journal entries are not exposed.
- The reviewed Staff role/task code does not query the private vault or journal tables.
- The user's progress view uses a count-only `SELECT COUNT(*)` query for the journal-entry metric; it does not fetch encrypted journal payloads.
- Logout calls `clear_private_session()`, which removes the in-memory master key and account binding.
- Journal plaintext is held in a local function result while the journal page is rendered; no separate decrypted-journal session-state cache was found in the reviewed paths.

These are static code-review observations, not runtime authorization tests. Owner/Staff privacy still requires automated role-based tests before release.

### Resolved staging source-syntax issue: `modules/core.py`

The accidental trailing triple-quoted block and console instructions were removed from `modules/core.py` in commit `d718801a1af57a1dc3a59bcbf38f8f266ece6cc4`. The staging CI now runs `python -m py_compile modules/core.py` on pushes and when this file changes in a pull request; the check passed in run 46363003074.

This resolves the syntax defect only. It does not establish that the module works at runtime or that it is integrated into the application. The reviewed `app.py` does not import or call `modules.core`; do not assume changes in this module affect the running app.

Remaining requirements:
- If this module is intended for the app, review its API and dependencies before adding a deliberate integration.
- Add focused runtime tests before wiring it into the app.
- Keep any integration separate from the Private Vault security work; do not combine broad app rewrites with security-sensitive changes.
- Verify the staging app entrypoint independently and keep production `main` untouched.

## Reviewed code locations

- `app.py`: `private_vault_lockouts` stores account-keyed failed attempts for PIN and recovery. `verify_private_vault_pin_attempt()` and `verify_and_recover_private_vault_pin()` serialize credential verification, counter changes, and successful reset/PIN rotation with `BEGIN IMMEDIATE`.
- `app.py`: vault creation and selected external integration errors use generic user-facing messages; targeted tests cover redaction.
- `modules/legacy_private_lock_store.py`: isolated durable attempt-state adapter for legacy string account IDs; not yet integrated.


## Current staging verification update — 2026-12-02

The following changes are present on `neurolens-staging-preview` only:

- PIN input validation is integrated into the legacy create, unlock, and recovery paths.
- Private-session inactivity expiry uses the tested pure policy helper and expires at the exact configured boundary; invalid timeout configuration fails closed.
- A random authentication-session reference is created after successful login, bound to a successful private-vault unlock, and cleared on logout. This is still same-Streamlit-session binding, not a cross-device session registry.
- Failed PIN and recovery-code attempts share a five-attempt / five-minute account-keyed lockout in the `private_vault_lockouts` SQLite table. Recovery-code format validation is integrated; successful PIN unlock resets the persistent counter, and recovery resets it atomically with the PIN update.
- The current regression suite for private-session cleanup and router fail-closed behavior passed in GitHub Actions run [46824768541](https://github.com/jaffrialina110-droid/neurolens/actions/runs/46824768541), commit `9ce344779503c17122703749103657f00ea6ed9f`. The protected-router regression suite also passed in run [46824204762](https://github.com/jaffrialina110-droid/neurolens/actions/runs/46824204762).
- The durable `SqliteLegacyPrivateLockAttemptStore` has isolated unit coverage for legacy PBKDF2 verification, atomic updates, concurrent attempts, account isolation, lockout expiry, and secret-free stored state. It remains an unintegrated helper.

## Database and persistence boundary

The legacy app's `DB_PATH` points to `APP_DIR / "neurolens_data.db"`, and `get_local_db()` opens that local SQLite file. The active lockout table is stored in this database; the optional Supabase client is not the application database and is not used for lockout storage. `database_connected()` only indicates that a Supabase client object was created; it does not establish persistence for the local SQLite file.

The active lockout therefore persists across browser/app sessions only if the host retains `neurolens_data.db`. Verify the actual staging host's persistent-volume configuration, restart behavior, backups, and restore process before relying on it for real private data. Use synthetic staging accounts only. Never copy production secrets or production database contents into staging.

## Remaining release blockers

- Verify that the hosted staging database file is retained across restarts and protected by backups/restore procedures; if not, configure a durable server-side database before release.
- Continue app-level runtime tests for unlock, recovery, login rotation, logout invalidation, account switching, lockout storage failures, and hosted restart persistence.
- Add and run Owner/Staff privacy runtime tests proving private-table requests are rejected before database access and Staff reads remain bound to the authenticated account.
- Review encrypted-journal plaintext lifecycle and minimize queries that load encrypted blobs when only counts are needed.
- Perform an explicit staging deployment and end-to-end test before considering any production release. No production merge or deployment is authorized by these staging changes.
