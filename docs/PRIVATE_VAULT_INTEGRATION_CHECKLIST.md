# Private Vault Integration Checklist

Status: initial login-session binding is present on staging; persistent attempt storage remains an isolated, unconnected adapter. This document does not claim end-to-end Private Vault integration.

## Release gate

Do not connect the Phase 1 Private Lock modules to the legacy Streamlit vault until every item below has an implementation and regression test. Keep all work on `neurolens-staging-preview`; never copy production secrets or the production database into staging.

## Required integration sequence

1. **Resolve trusted identity**
   - Obtain the authenticated account ID only from the server-side authentication layer.
   - Resolve a stable authenticated-session reference from trusted server state.
   - Staging login now creates a fresh unpredictable server-side reference after each successful login, rotates it on every login, and invalidates it on logout. It is not accepted from client input. See `app.py` and the legacy review document.
   - Test same-account login rotation and logout invalidation in addition to account switching.

   - Never accept either value from form fields, query parameters, browser storage, or a journal record.
   - Reject missing, changed, padded, malformed, or unsupported identity values before reading or changing vault state.

2. **Persist failed PIN attempts**
   - For legacy string account IDs, use `SqliteLegacyPrivateLockAttemptStore`; for Phase 1 integer IDs, use `SqlitePrivateLockAttemptStore`. Initialize either only against an explicitly configured, separate staging database.
   - Key counters by the trusted canonical account ID.
   - Use `verify_and_record_attempt()` so lockout checks, PIN verification, and attempt updates are serialized in one transaction.
   - Do not call `record_attempt()` after separately verifying a PIN in application code; that split flow can race.
   - Keep the PIN and PIN hash out of attempt-state rows, logs, and UI messages.
   - Test persistence across fresh Streamlit sessions, parallel attempts, lockout expiry, successful reset, and database failure.

3. **Bind the unlocked vault session**
   - After successful persistent PIN verification and successful decryption, create the server-side record with `unlock_private_session()`.
   - On every private-vault access, call `validate_private_session()` with the current trusted account ID and current authenticated-session reference.
   - A missing or changed identity/session reference, timeout, malformed record, or clock rollback must lock the vault.
   - Never treat the private-session record itself as proof of account identity.

4. **Clear key material on every lock path**
   - The pure `locked_private_session()` helper only returns a locked metadata record; it does **not** clear Streamlit state or erase a key.
   - The Streamlit integration must explicitly remove `private_master_key` and any decrypted journal cache whenever the vault locks, times out, logs out, switches accounts, encounters an authentication/session mismatch, or fails validation.
   - Do not retain plaintext journal content in session state after locking.
   - Add tests that assert the key and decrypted cache are absent after every lock path.

5. **Sanitize errors**
   - Replace raw database exception text from vault creation and vault operations with generic user-facing messages.
   - Keep diagnostics only in protected server logs, with PINs, recovery codes, keys, and journal content redacted.
   - Test that exception text and secret values never appear in UI responses or audit events.

6. **Preserve existing data and privacy**
   - Do not drop, recreate, or rewrite existing vault or journal tables as part of integration.
   - Use explicit, backward-compatible migrations with rollback/recovery tests.
   - Owner and Staff interfaces must not read journal plaintext, PIN hashes, recovery hashes, or encryption keys.
   - Keep staging synthetic-data-only and use a separate staging database and credentials.

## Current known gaps

- `modules/core.py`'s accidental trailing instructions were removed in commit `d718801a1af57a1dc3a59bcbf38f8f266ece6cc4`; the new CI syntax check passed in run 46363003074. This resolves syntax only: the reviewed `app.py` does not import or call `modules.core`, and no runtime integration has been verified. Do not treat this module as active application functionality; review its API and add focused runtime tests before any deliberate integration.


- The legacy app still uses Streamlit session-state values for failed-attempt counting and lockout. `modules/legacy_private_lock_store.py` now supports canonical string account IDs and an atomic verifier callback compatible with the legacy app's split PBKDF2 salt/hash format. Regression coverage includes callback success/reset, verifier exception rollback, exact-boolean validation, lockout short-circuiting without invoking the verifier, and concurrent wrong-PIN attempts; CI run `46364688788` passed. These isolated tests do not make the adapter active in the app. Do not connect it until a separate persistent staging database and deployment configuration are available; the current `APP_DIR/neurolens_data.db` SQLite file may be ephemeral in hosted Streamlit.
- Vault creation and selected database/Supabase/Europe PMC integration failures now use generic user-facing messages; targeted regression tests cover the sanitized error paths. The latest CI run on `c34aadf` passed.
- Staging `app.py` creates a fresh unpredictable auth-session reference after successful login, clears it on logout, requires it before vault unlock, and binds each private unlock to both account ID and that reference. Password changes also increment the account's server-side `session_generation`; protected page dispatch revalidates it, so other sessions are revoked on their next protected access. Regression tests cover session rotation, logout, account deactivation, generation mismatch, and fail-closed database errors. This is not a persistent cross-device session registry independent of the existing SQLite account store.
- The legacy vault integration has not been verified end-to-end. The staging branch has focused tests for the existing session binding and key-clearing behavior, but persistent PIN-attempt storage is still not connected. Do not describe the live vault as having durable PIN rate limiting.
- The legacy inactivity check expires at the exact timeout boundary (`elapsed >= timeout`) and calls `clear_private_session()` to discard the in-memory key. Regression tests cover the exact timeout boundary, clock rollback, account/session mismatch, and missing key fail-closed behavior.
- The legacy progress view now uses `SELECT COUNT(*)` for the journal-entry metric and does not fetch encrypted journal payloads. Keep this count-only behavior covered during future dashboard changes.
- The old `modules/security.py` Private Ask Ayna prototype is disabled on staging because it used a shared default PIN and unsalted SHA-256. Regression tests verify that the legacy chat/AI handlers and PIN prompt are not exposed. Do not re-enable it; a replacement must use the reviewed account-bound private-vault flow and pass the integration checklist before exposure.
- The Owner dashboard's current displayed tables do not include private journal/vault tables, and the reviewed Staff task/role code does not query them. This is a static review only; automated Owner/Staff privacy tests remain a release requirement.


## Verification required before release

- Unit tests for each helper and integration adapter.
- Integration tests using a disposable staging database and synthetic accounts.
- Fresh-session and concurrent-request tests for persistent rate limiting.
- Account-switch, logout, session-rotation, inactivity-timeout, and clock-rollback tests.
- Key/cache clearing tests for every lock path.
- Error-redaction and Owner/Staff privacy tests.
- A separate staging deployment review before any production release.

Production `main`, production secrets, and the live Streamlit deployment remain outside this work.
