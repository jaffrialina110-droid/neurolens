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
- Change the legacy expiry condition to expire at `elapsed >= timeout_minutes * 60` when a reviewed integration is undertaken.
- Add an isolated testable adapter or a controlled Streamlit integration test for the legacy boundary.
- On expiry, ensure the decryption key and any plaintext cache are cleared.

### Confirmed login and logout integration points

A focused read-only inspection of `page_account()` confirms the successful login branch sets `authenticated = True`, `user`, and `user_id` immediately after `authenticate_user()` succeeds, then writes the login audit event and reruns the app. The logout branch writes its audit event, calls `clear_private_session()`, clears the three account session fields, clears AI message history, and reruns. Neither branch currently creates, rotates, or invalidates a distinct authentication-session reference. These are the precise future integration points; no login/logout code was changed during this review.

### High priority: legacy authentication has no stable session reference for vault binding

The reviewed legacy account flow stores `authenticated`, `user`, and `user_id` in Streamlit session state, but it does not create or rotate a distinct authenticated-session reference. The isolated private-session helper requires both the account ID and a trusted authenticated-session ID. Therefore, account-ID binding alone cannot detect a same-account login/session rotation in the legacy flow.

Required remediation:
- Generate an unpredictable session reference server-side after each successful login; never accept it from a browser field or URL.
- Rotate it on every new login and invalidate it on logout or authentication failure.
- Pass that trusted reference to the private-session helper only after main authentication is independently checked.
- Add tests for login rotation, logout invalidation, same-account new-session invalidation, and account switching.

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
