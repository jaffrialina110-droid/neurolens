# Legacy Private Vault Security Review

Status: staging-only hardening is partially integrated; persistent account-level PIN/recovery lockout is still NOT integrated.

Scope: review and incremental changes to `app.py` on `neurolens-staging-preview`, especially the existing Private Journal vault functions. This document distinguishes implemented staging changes, isolated tested helpers, and remaining release blockers. It does not describe or certify the production deployment.

## Findings

### High priority before real private content: failed-attempt lockout is session-local

In `unlock_private_vault()`, failed attempts and the five-minute lockout are stored in Streamlit session state (`private_failed_attempts` and `private_lock_until`). These values are initialized in the app's `DEFAULT_STATE`, so a fresh browser/session can start with a fresh counter. This is not a durable per-account rate limit and can be bypassed by starting a new session.

Required remediation:
- Persist failed-attempt state in trusted server-side storage keyed by the authenticated account ID.
- Enforce the check and attempt update atomically so parallel requests cannot race.
- Keep PIN verification and lockout decisions server-side; do not accept a client-supplied account ID, hash, or timestamp.
- Add tests for counter persistence across sessions and concurrent attempts.

The isolated `SqliteLegacyPrivateLockAttemptStore` provides a tested persistence primitive for legacy string account IDs, including atomic verification/attempt updates, but it is not wired into `app.py`. Do not treat its existence as protection for the legacy vault.

### Medium priority: database errors are returned to the UI during vault creation

In `create_private_vault()`, SQLite failures are now returned as a generic user-facing error rather than exposing exception text. Detailed diagnostics should remain in appropriately protected server logs.

### Integration and release boundary

- Do not connect the isolated helper to the live application until the legacy account identity, trusted database connection, transaction behavior, and failure/recovery paths have dedicated tests.
- Keep the existing user data and vault records intact; any future migration must be explicit, reviewed, and backward-compatible.
- The Owner/Staff interfaces must not gain access to private journal content or PIN/recovery secrets.
- The app's existing session-local lockout must not be described as durable account-level protection.
- This review does not establish that the live deployment has changed. The production `main` branch and live app remain untouched.


### Medium priority: legacy inactivity timeout accepts the exact expiry boundary

In `private_session_active()`, the legacy check expires a session only when elapsed time is greater than the configured timeout. At exactly ten minutes, the session is still accepted and its activity timestamp is refreshed. The isolated Phase 1 helper already uses an inclusive expiry check and now has regression tests immediately before, at, and after the boundary; those tests do not change or prove the legacy function.

Required remediation:
- The staging legacy `app.py` now calls the pure `modules.legacy_private_session.private_session_expired()` policy and clears the private session (including its in-memory master key) when the policy reports expiry.
- `tests/test_legacy_private_session.py` covers just-before, exact, and after the ten-minute boundary, clock rollback, and invalid values. CI is running for this integration; this is a focused policy test, not a full Streamlit runtime test.
- No separate decrypted-journal session-state cache was found in the reviewed paths; this does not replace a broader plaintext-lifecycle review.

### Confirmed login and logout integration points

A focused read-only inspection of `page_account()` confirms the successful login branch sets `authenticated = True`, `user`, and `user_id` immediately after `authenticate_user()` succeeds, then writes the login audit event and reruns the app. The logout branch writes its audit event, calls `clear_private_session()`, clears the three account session fields, clears AI message history, and reruns. Neither branch currently creates, rotates, or invalidates a distinct authentication-session reference. These are the precise future integration points; no login/logout code was changed during this review.

### Initial legacy login-session binding added on staging

The staging `app.py` now imports `new_auth_session_id()`. After successful password authentication, it clears any prior private unlock, creates a fresh unpredictable reference, and stores it in Streamlit server-side session state. Logout clears the private key/session binding and removes that authentication-session reference. `unlock_private_vault()` refuses to unlock if the reference is missing or malformed, and a successful unlock binds the private session to both the account ID and current authentication-session reference. `private_session_active()` invalidates the unlock if that reference changes; `clear_private_session()` removes the private binding.

Commits: `88ad628b590115e60cc549f61e7688e702e9bf04` and `522d880e0e9701ef38335a983eaf86a371017b3b`.

Scope limitation: this is an initial same-Streamlit-session binding, not a full authoritative server-side session registry. It does not provide server-side revocation across devices, a persistent account session generation, or durable PIN-attempt integration. Focused runtime tests for the legacy app wiring and the full CI run are still required. Existing active browser sessions created before this change may need a fresh logout/login before they can unlock the vault.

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
- The user's progress view queries the current user's journal rows to display a count only; it does not render journal plaintext. Its query currently selects all columns, so a future hardening pass should select only a count (or a minimal identifier) to avoid unnecessarily loading encrypted blobs.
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

- `app.py`: `DEFAULT_STATE` initializes the failed-attempt and lockout session keys.
- `app.py`: `unlock_private_vault()` increments those session keys and sets a five-minute lockout after five failures.
- `app.py`: `create_private_vault()` returns the raw SQLite exception string.
- `modules/private_lock_store.py`: isolated durable attempt-state adapter; not yet integrated.


## Current staging verification update — 2026-11-30

The following changes are present on `neurolens-staging-preview` only:

- PIN input validation is integrated into the legacy create, unlock, and recovery paths.
- Private-session inactivity expiry uses the tested pure policy helper and expires at the exact configured boundary; invalid timeout configuration fails closed.
- A random authentication-session reference is created after successful login, bound to a successful private-vault unlock, and cleared on logout. This is still same-Streamlit-session binding, not a cross-device session registry.
- Failed PIN and recovery-code attempts share a five-attempt / five-minute lockout in Streamlit session state. Recovery-code format validation is integrated, and successful recovery resets the in-memory counter and lockout.
- The corrected recovery-code validation test suite completed successfully in GitHub Actions run [46367892991](https://github.com/jaffrialina110-droid/neurolens/actions/runs/46367892991), commit `98a9077e86f7e009abad8da6272487c44bb08956`.
- The durable `SqliteLegacyPrivateLockAttemptStore` has isolated unit coverage for legacy PBKDF2 verification, atomic updates, concurrent attempts, account isolation, lockout expiry, and secret-free stored state. It remains an unintegrated helper.

## Database and persistence boundary

The legacy app's `DB_PATH` points to `APP_DIR / "neurolens_data.db"`, and `get_local_db()` opens that local SQLite file. The optional Supabase client is initialized from secrets, but the reviewed `app.py` does not use it as the application database or as a connection provider for the lockout store. Therefore `database_connected()` only indicates that a Supabase client object was created; it does not establish that the legacy vault database or lockout counters are durably persisted there.

Do not connect the persistent lockout store to the local app database or an unverified Supabase client. Before integration, configure a separate trusted staging database with durable persistence, server-side credentials, backups, and a connection factory that returns a verified SQLite connection (or implement and test a separate transactional adapter for the selected database). Use synthetic staging accounts only. Never copy production secrets or production database contents into staging.

## Remaining release blockers

- Replace session-local lockout with persistent, per-account lockout for both PIN unlock and recovery, using one atomic transaction and trusted account identity.
- Add app-level runtime tests for unlock, recovery, login rotation, logout invalidation, account switching, and storage failures.
- Add authorization tests proving Owner/Staff cannot access private journal content or PIN/recovery material.
- Review encrypted-journal plaintext lifecycle and minimize queries that load encrypted blobs when only counts are needed.
- Perform an explicit staging deployment and end-to-end test before considering any production release. No production merge or deployment is authorized by these staging changes.
