# Private Vault Integration Checklist

Status: staging now integrates account-keyed PIN/recovery attempt lockout in the legacy app's local SQLite database, plus login-session binding and key cleanup. Durability across hosted restarts is not verified; the deployment's local-filesystem persistence must be confirmed before release. This document does not certify production or end-to-end deployment behavior.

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

2. **Persist failed PIN attempts — staging implementation present, deployment durability pending**
   - The legacy app creates `private_vault_lockouts` in `initialize_private_journal()` and uses `private_vault_lockout_state()` / `record_private_vault_failure()` for both PIN unlock and recovery.
   - `record_private_vault_failure()` uses `BEGIN IMMEDIATE` and a parameterized upsert; the shared counter locks after five failures for five minutes. PIN and recovery failures use the same account-keyed row.
   - Successful PIN unlock clears the counter before exposing the master key. Recovery now updates the PIN and deletes the lockout row in the same transaction; a reset failure rolls back the PIN update.
   - The separate `modules/legacy_private_lock_store.py` adapter remains an isolated helper and is not the active app path.
   - The app currently stores this state in `APP_DIR / "neurolens_data.db"`. It persists across app sessions only while that SQLite file is retained. Verify durable storage, backup/restore, and restart behavior in the actual staging host before release; do not assume local filesystem persistence.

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


- The legacy app now uses the `private_vault_lockouts` SQLite table for both PIN and recovery failures. The active path keys counters by authenticated account ID, uses `BEGIN IMMEDIATE` for atomic failure updates, and applies a shared five-failure / five-minute lockout. Runtime tests cover the fifth failure, shared PIN/recovery attempts, reset after successful unlock, and lockout cleanup during recovery. `modules/legacy_private_lock_store.py` remains a separate isolated adapter and is not used by this app path. The active database defaults to `APP_DIR / "neurolens_data.db"` and now supports a server-side `NEUROLENS_DB_PATH` override for a host-mounted persistent volume. This path override does not itself provide durability; whether the actual hosting platform preserves the configured file across restarts remains unverified. See `docs/DEPLOYMENT_STORAGE_AUDIT.md` for the required host, restart, backup, and restore checks.
- Vault creation and selected database/Supabase/Europe PMC integration failures now use generic user-facing messages; targeted regression tests cover the sanitized error paths. The latest CI run on `c34aadf` passed.
- Staging `app.py` creates a fresh unpredictable auth-session reference after successful login, clears it on logout, requires it before vault unlock, and binds each private unlock to both account ID and that reference. Password changes also increment the account's server-side `session_generation`; protected page dispatch revalidates it, so other sessions are revoked on their next protected access. Regression tests cover session rotation, logout, account deactivation, generation mismatch, and fail-closed database errors. This is not a persistent cross-device session registry independent of the existing SQLite account store.
- Staging app-level tests exercise vault creation, unlock, recovery, persistent PIN/recovery lockout, and key cleanup using disposable SQLite databases. They do not prove that the hosted staging filesystem retains `neurolens_data.db` across restarts. Do not claim production durability or production deployment verification.
- The legacy inactivity check expires at the exact timeout boundary (`elapsed >= timeout`) and calls `clear_private_session()` to discard the in-memory key. Regression tests cover the exact timeout boundary, clock rollback, account/session mismatch, and missing key fail-closed behavior.
- The legacy progress view now uses `SELECT COUNT(*)` for the journal-entry metric and does not fetch encrypted journal payloads. Keep this count-only behavior covered during future dashboard changes.
- The old `modules/security.py` Private Ask Ayna prototype is disabled on staging because it used a shared default PIN and unsalted SHA-256. Regression tests verify that the legacy chat/AI handlers and PIN prompt are not exposed. Do not re-enable it; a replacement must use the reviewed account-bound private-vault flow and pass the integration checklist before exposure.
- The Owner dashboard's current displayed tables do not include private journal/vault tables, and the reviewed Staff task/role code does not query them. This is a static review only; automated Owner/Staff privacy tests remain a release requirement.


## Recovery-code single-use rotation and acknowledgement — implemented on staging; hosted verification pending

The legacy recovery implementation generates a fresh recovery code after a successful PIN reset and atomically updates the recovery salt, hash, and wrapped master key alongside the new PIN material. The old recovery code is invalidated by the same transaction. The replacement plaintext code is returned only to the recovery caller and placed in transient server-side session state for one-time display; it is not stored in the database.

The recovery UI now:
- Displays a warning that the previous code is no longer valid.
- Keeps the replacement code visible across ordinary Streamlit reruns.
- Requires an explicit “I have saved my recovery code” acknowledgement before clearing the transient code from session state.
- Clears transient recovery credentials on vault lock, logout, account switching, and forced session cleanup.

Regression coverage:
- `tests/test_legacy_private_vault_runtime.py` tests code rotation, old-code rejection, same-master-key recovery, concurrent reuse prevention, and transaction rollback.
- `tests/test_private_recovery_code_acknowledgement.py` adds source-contract tests for display-before-acknowledgement, explicit user-facing warning/button, and no database persistence from the acknowledgement UI.

Important UX boundary: the replacement code is held only in transient session state. If the user logs out, switches accounts, locks the vault, or the session is forcibly cleared before saving it, the displayed replacement code is discarded and cannot be retrieved from the database. The user must preserve it before leaving the recovery screen.

Remaining release gates:
- Exercise the recovery interaction manually on an isolated hosted staging deployment, including reruns/navigation and interrupted sessions.
- Verify hosted durability, backups, and restore behavior.
- Keep the vault locked after recovery until the user unlocks with the new PIN.

Status: the prior reusable-recovery-code issue and the missing explicit acknowledgement control are addressed in staging code. Hosted recovery UX and durability remain unverified.

## Verification required before release

- Unit tests for each helper and integration adapter.
- Integration tests using a disposable staging database and synthetic accounts.
- Fresh-session and concurrent-request tests against the configured staging database, plus explicit restart-persistence verification on the actual host.
- Account-switch, logout, session-rotation, inactivity-timeout, and clock-rollback tests.
- Key/cache clearing tests for every lock path.
- Error-redaction and Owner/Staff privacy tests.
- A separate staging deployment review before any production release.

Production `main`, production secrets, and the live Streamlit deployment remain outside this work.
