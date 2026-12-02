# Phase 1 Integration Review (Non-Destructive)

**Status:** Review only. This document does not authorize merging, deployment, database migration, or changes to production user data.

## Current verified architecture

The existing Streamlit application in `app.py` already owns the active account flow:

- `register_user(username, email, password, display_name)`
- `authenticate_user(identifier, password)`
- `page_account()`
- Existing SQLite `users` table with text IDs, username, email, PBKDF2 password hash + separate salt, display name, role, created timestamp, and active flag.
- Related `user_settings`, `ai_conversations`, `ai_messages`, `journal_entries`, `audit_logs`, and other user-owned tables.

The new Phase 1 `modules/auth.py` and `modules/storage.py` define a separate account/storage model:

- Integer auto-increment user IDs.
- `password_hash` stored as a combined salt:digest string.
- Different profile and activity tables.
- New standalone database path `neurolens.sqlite3` by default.

These schemas and identity formats are not interchangeable. Calling the new `render_auth()` or switching existing pages to `modules.auth.current_user()` would create a second account system and could orphan or mis-associate existing user data. **Do not wire the new auth module directly into the live app.**

## Credential configuration finding

The existing `app.py` reads `SUPABASE_KEY` and uses it only in the inspected code path to initialize a Supabase client; the current account and data helpers inspected here use local SQLite. The key name does not prove whether the value is an anon/publishable key or a privileged service-role key. Treat it as potentially privileged until verified in the Supabase dashboard. The source contains no other direct `SUPABASE_KEY` references beyond secret loading, client initialization, and the client-status helper.

The new `modules/config.py` intentionally reads only `SUPABASE_ANON_KEY` and never falls back to `SUPABASE_KEY`. Keep that separation. Do not print, log, commit, or request secret values in chat. If the existing value is a service-role key, it must remain server-side only and must never be exposed to browser/client code.

## Safe integration decision

1. Keep the existing `app.py` account flow as the sole account source of truth during this review.
2. Do not run both auth systems in parallel for real users.
3. Before any migration, create a verified backup of the production SQLite database and test restore from that backup.
4. Inspect the actual deployed database location and persistence behavior. A local SQLite file on an ephemeral hosting filesystem is not a reliable production persistence strategy.
5. Prepare a read-only inventory of users and dependent records. Do not copy password hashes or private content to a staging environment unless the migration design explicitly requires it and the user approves.
6. Build a schema mapping and migration script that preserves existing user IDs or maintains a deterministic old-ID to new-ID mapping across every user-owned table.
7. Validate foreign-key relationships, row counts, duplicate usernames/emails, password verification compatibility, and rollback on a disposable staging copy.
8. Only after a separate Supabase staging project is configured, test Supabase Auth and Row Level Security using the anon/publishable key. Never use the service-role key in client code. Test each user's access isolation with separate test accounts.
9. Keep the PR in Draft until staging authentication, persistence, backup/restore, and privacy tests pass.

## Existing schema compatibility map

| Concern | Existing app | New isolated module | Integration requirement |
|---|---|---|---|
| User ID | Random text ID | SQLite integer ID | Preserve/map IDs before migration |
| Password storage | Separate salt + digest columns | Combined salt:digest | Explicit verifier/migration compatibility test |
| Account status | `active` flag and `role` | Not represented equivalently | Preserve authorization/status semantics |
| Settings | `user_settings` per account | Not present | Preserve language preference and future settings |
| AI history | Conversation + message tables | Not present | Define retention, export, deletion, and access controls |
| Private journal | Encrypted content field | Plain `content` column in new storage schema | Do not migrate into plaintext storage |
| Audit trail | `audit_logs` | `activity_log` | Define event mapping and retention |

## Additional authentication test coverage

The isolated test suite now also checks case-insensitive username/email login and verifies that a corrupted stored password hash fails closed (login returns no user). These tests exercise the standalone helper only; they do not validate the existing `app.py` account flow or production authentication.

## Current release gate

- [x] Isolated Phase 1 CI checks pass.
- [x] Existing account schema and new module schema compared.
- [x] Direct auth replacement identified as unsafe.
- [ ] Supabase staging project and non-production credentials configured.
- [ ] Existing database backup and successful restore verified.
- [ ] Persistent production storage plan verified.
- [ ] Migration/adapter tested on a disposable copy.
- [ ] Auth, RLS, account isolation, and private-data tests pass.
- [ ] Explicit approval before any merge or production deployment.

**Release decision: HOLD.** This branch is a tested foundation, not a production-ready account migration. Main branch and live deployment must remain unchanged until every release gate above is addressed.


## Private-space PIN security review (isolated primitives)

A separate, framework-independent helper now exists in
`modules/private_lock.py`:

- PINs must be 6–12 ASCII digits.
- PIN hashes use PBKDF2-HMAC-SHA256 with a per-PIN random 16-byte salt and
  600,000 iterations; the encoded value contains the algorithm, iteration
  count, salt, and digest, never the raw PIN.
- Verification uses constant-time digest comparison and fails closed on
  malformed encodings.
- Attempt-state helpers support a five-failure, five-minute timed lockout.
- A private-session timeout helper supports a 15-minute inactivity deadline.

The helper is not yet wired into the existing Private Ask Ayna / Personal
Healing interface. The legacy `modules/security.py` prototype was disabled on
the staging branch because it used a shared default PIN and unsalted SHA-256;
regression tests confirm that its chat/AI handlers and PIN prompt are not
exposed. It must not be re-enabled or treated as production protection. A
replacement requires a separately reviewed account-bound integration, durable
attempt storage, encrypted content, secure recovery, and end-to-end tests.

Attempt counters and unlock timestamps must be stored and checked in trusted
server-side state; client-controlled values are not authoritative. A future
implementation also needs account re-authentication for PIN reset, secure
recovery, encrypted private-content storage, session invalidation, and
cross-device behavior. These helpers alone do not provide those controls.
