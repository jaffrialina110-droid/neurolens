# Legacy Private Vault Security Review

Status: review finding recorded; no legacy application code changed.

Scope: read-only review of `app.py` on `neurolens-staging-preview`, especially the existing Private Journal vault functions. The isolated Phase 1 Private Lock helpers are not yet integrated with this legacy flow.

## Findings

### High priority before real private content: failed-attempt lockout is session-local

In `unlock_private_vault()`, failed attempts and the five-minute lockout are stored in Streamlit session state (`private_failed_attempts` and `private_lock_until`). These values are initialized in the app's `DEFAULT_STATE`, so a fresh browser/session can start with a fresh counter. This is not a durable per-account rate limit and can be bypassed by starting a new session.

Required remediation:
- Persist failed-attempt state in trusted server-side storage keyed by the authenticated account ID.
- Enforce the check and attempt update atomically so parallel requests cannot race.
- Keep PIN verification and lockout decisions server-side; do not accept a client-supplied account ID, hash, or timestamp.
- Add tests for counter persistence across sessions and concurrent attempts.

The isolated `SqlitePrivateLockAttemptStore` provides a tested persistence primitive, but it is not wired into `app.py`. Do not treat its existence as protection for the legacy vault.

### Medium priority: database errors are returned to the UI during vault creation

In `create_private_vault()`, the SQLite exception text is returned directly in the user-facing result. Database exception messages can expose implementation details. Replace this with a generic user-facing error and keep detailed diagnostics in appropriately protected server logs.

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
