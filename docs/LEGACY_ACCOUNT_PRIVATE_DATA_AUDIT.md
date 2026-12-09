# Legacy Account, Private Data, Owner and Staff Audit

**Branch:** `neurolens-staging-preview`  
**Scope:** Read-only source inspection of `app.py` and the isolated Phase 1 boundary documents.  
**Date:** 2026-11-28  
**Status:** Findings only. No production data, credentials, database, or account flow was accessed or changed.

## Executive summary

The legacy app contains account registration/login, encrypted journal routines, Personal Healing session-only reflections, an owner dashboard, and a staff workspace. These are source-code features, not evidence of a secure or operationally verified deployment. The Phase 1 auth/storage modules remain isolated and are not a drop-in replacement for the legacy text-ID account system.

Do not invite real users to store sensitive information in this staging build until the blockers below are addressed and tested against a separate synthetic-data environment.

## Confirmed source findings

### 1. Legacy account and session

- Registration and login use the local SQLite database at `APP_DIR / "neurolens_data.db"`.
- The legacy user ID is a random text ID. Login checks the account's `active` flag, but `current_user()` subsequently trusts the Streamlit session-state flag and cached user object without re-reading account status.
- Logout clears the app's authentication fields and AI message list, but a server-side session identifier/version and cross-session revocation mechanism are not present in the inspected accessor.
- Account records and user data are therefore tied to the local SQLite deployment model; no durable shared database or multi-instance consistency was verified.

**Required:** move account/session authority to a durable server-side identity/session layer; check active status and session generation on protected requests; add revocation and expiry tests; preserve legacy IDs through a reviewed migration.

### 2. Private Journal

- Journal entry content is encrypted before insertion into `journal_entries.encrypted_content`, using a per-vault master key wrapped by PIN-derived and recovery-code-derived keys.
- The journal query filters entries by the current session's user ID. Delete also filters by both entry ID and current user ID.
- The UI has a 10-minute private-session timeout and a five-failed-attempt / five-minute lockout counter.
- The failed-attempt counter and lock-until timestamp are stored in Streamlit session state, not in durable shared storage. A fresh session can therefore reset the local counter; this is not robust cross-session rate limiting.
- The unwrapped master key is held in Streamlit session state while the vault is unlocked.
- The journal uses the legacy local SQLite database. Persistence, backups, key recovery after deployment changes, and multi-instance behavior have not been verified.

**Required:** move rate-limit state to durable atomic storage; bind unlock state to a verified authenticated session; clear key material on logout/session revocation; validate timeout behavior; test recovery and backup/restore; review server-side key handling and deployment persistence before real data use.

### 3. Personal Healing

- Mood, energy, and reflection check-ins are appended to Streamlit session state and described in the UI as session-only.
- Prompt reflections are also stored in session state and described as session-only.
- No durable user-scoped storage or private-lock gate is used by these check-in/reflection controls in the inspected page.

**Required:** keep this explicitly session-only until the user asks for durable storage; if persistence is added, make it opt-in, owner-scoped, encrypted where appropriate, and excluded from staff/owner views by default.

### 4. Owner Control Center

- Access requires a logged-in session and an email match against the configured owner email.
- The dashboard reads platform-wide account metadata, appointment information, bookmark metadata, AI message metadata, and audit records.
- The inspected owner queries do not select private journal entry content or AI message content.
- The page itself warns that dashboard checks do not replace database-level security, RLS, or server-side authorization.

**Required:** protect owner configuration outside source; enforce authorization at every owner data function, not only page rendering; add negative tests for ordinary users and altered session state; minimize displayed personal metadata and audit every privileged operation.

### 5. Staff Workspace

- Staff role records and task operations are implemented in the legacy app.
- Staff task reads are filtered to assigned user for non-Admin roles; the Admin role can read all tasks.
- Task updates use assignment filtering for non-Admin roles, while Admin updates are global.
- The inspected workspace checks staff permissions before task-status updates, but the broader staff-management and role-assignment paths require a dedicated authorization review.

**Required:** centralize role/permission checks in server-side service functions; prevent ordinary staff from assigning roles or escalating privileges; test inactive/revoked staff, forged IDs, cross-assignment access, and Admin-only actions.

## Integration boundary

- Do not wire the Phase 1 integer-ID storage helpers directly to legacy text IDs.
- Do not store journal content in the Phase 1 plaintext journal table.
- Do not copy production secrets or production data into staging.
- Use a separate staging database and synthetic accounts only.
- Keep production branch, production app, and production database unchanged until explicit owner approval.

## Staging remediation: owner data-access authorization

A follow-up review found that the Owner Control Center page checked owner access,
but its two shared data helpers (owner_safe_count and owner_recent_records)
did not independently enforce authentication and owner authorization. A future
internal caller could therefore invoke those helpers without passing through
the page-level gate.

On neurolens-staging-preview, both helpers now call require_login() and
is_neurolens_owner() before any database read. They fail closed with empty
results when either check fails. Regression tests cover unauthenticated and
non-owner callers and assert that no database query occurs.

This is a staging code change and test-level verification only. It does not
replace database-level authorization, Supabase RLS, or a full runtime review.

## Next verification gates

1. Add isolated tests for session revocation, account deactivation after login, and session expiry.
2. Add durable, atomic journal attempt-limit tests across multiple sessions.
3. Add two-user journal read/delete isolation tests against the legacy schema in a disposable test database.
4. Add owner/staff negative authorization tests, including privilege escalation and task reassignment.
5. Verify persistence and backup/restore on a separate staging database.
6. Complete security review and obtain explicit approval before integrating or releasing.

## What this audit does not claim

This is a source-level inspection, not a penetration test, live runtime test, cryptographic audit, or proof that user data is safe. No production changes were made.


## 2026-12-09 source-review correction and verification addendum

This addendum supersedes the earlier **Personal Healing** description above where it
says check-ins and reflections are session-only. That description reflected an
older source state and is no longer accurate for the current staging branch.

### Personal Healing — current staging source

- `page_personal_healing()` requires a valid authenticated account and an active,
  account-bound private-vault session before rendering reflection/check-in inputs.
  If the private session is locked or expired, the page directs the user to unlock
  the Private Journal and returns without rendering those inputs.
- Check-ins and reflections are persisted in `personal_healing_entries`, with
  payloads encrypted using the private vault master key before database insertion.
- Reads select only the current authenticated user's rows, ordered newest first,
  with a bounded limit of 100. Invalid or undecryptable records are omitted.
- Locking the vault removes decrypted/private Personal Healing form copies from
  Streamlit session state. Logout/account changes clear account-scoped transient
  content. Persistent encrypted records remain in the database.
- The Owner Control Center's current data-access helpers use fixed allowlists;
  private healing and journal tables are not in the owner count/read allowlists.
  Regression tests assert that private healing content is not copied into the
  Owner dashboard.
- Runtime isolation tests use a temporary synthetic SQLite database and a
  reversible test-only encryption stub; production cryptography is covered by
  separate Private Vault tests. These are test-level checks, not a hosted
  deployment or penetration test.

### Authentication/session revalidation — current staging source

- `require_login()` rechecks the account's active state and session-generation
  value against the database and validates the browser session binding.
- The private-vault session is bound to both the current account ID and auth
  session ID, has a timeout, and clears the in-memory master key and decrypted
  caches when locked or invalidated.
- These controls are verified by isolated unit/runtime tests. They do not make
  the local SQLite deployment durable, provide cross-instance consistency, or
  replace database-level authorization/RLS.

### Remaining limitations and release blockers

- The app still uses its legacy SQLite data store unless an explicitly mounted
  database path is configured. A path override alone does not provide durable
  hosted storage.
- A real hosted staging app, managed database credentials, restart/redeploy
  persistence test, and isolated backup/restore verification remain outstanding.
- No live user records or production database were inspected. No migration SQL
  or RLS policy was deployed. Private Healing and Vault should not be treated as
  production-ready solely because isolated tests pass.
- The earlier requirements to validate durable, atomic private-lock attempt
  limiting across sessions and to complete a separate security review remain
  open unless independently verified by later evidence.

**Verification basis:** source review of the staging branch at the time of this
addendum, plus the isolated test suite. Latest CI run `48234333024` completed
successfully with 677 tests. This does not validate hosted staging, production
storage, or real account data.
