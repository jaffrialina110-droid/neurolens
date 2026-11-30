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

## Reviewed code locations

- `app.py`: `DEFAULT_STATE` initializes the failed-attempt and lockout session keys.
- `app.py`: `unlock_private_vault()` increments those session keys and sets a five-minute lockout after five failures.
- `app.py`: `create_private_vault()` returns the raw SQLite exception string.
- `modules/private_lock_store.py`: isolated durable attempt-state adapter; not yet integrated.
