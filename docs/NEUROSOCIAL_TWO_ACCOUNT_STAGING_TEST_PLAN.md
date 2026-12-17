# NeuroSocial Two-Account Staging Test Plan

## Status and safety boundary

This is a manual acceptance-test plan, not evidence of a deployed or working hosted feature.

- Target: `neurolens-staging-preview` only.
- Use synthetic accounts and synthetic content only.
- Never use production credentials, production databases, real patient information, or real user accounts.
- The NeuroSocial route is present on the staging branch but is disabled by default. Do not set `NEUROLENS_ENABLE_POSTGRES_NEUROSOCIAL=1` until a separate staging database, staging-only secrets, and verified account-identity links are ready.
- Do not run these tests against the production app or database.

## Entry criteria

- [ ] A separate Streamlit staging app is connected to this repository and the exact staging branch.
- [ ] Staging uses its own managed durable database and staging-only secrets.
- [ ] Database contains only synthetic test fixtures.
- [ ] Acting identity comes from a verified authenticated session, not a user-controlled UI field.
- [ ] Migrations are reviewed and applied only to staging.
- [ ] PostgreSQL migrations 001–009 are applied in order on the disposable staging database. Migration 006 creates only the directional `friend_mutes` table and its lookup index; migration 007 enforces participant-specific game payload and score/status integrity; migration 008 adds the moderator allowlist and append-only audit; migration 009 adds database-enforced moderation functions. The moderator login receives function EXECUTE only, not direct report/audit table DML or TRUNCATE privileges.
- [ ] Staging backup and restore have been tested on a disposable staging copy.
- [ ] CI passes for the exact commit under test.
- [ ] The staging feature flag remains absent/disabled in production; production has no staging database credentials or staging-only secrets.

If any item is missing, stop hosted testing. Continue only isolated automated tests; do not claim hosted end-to-end verification.

## Synthetic accounts

Create two active synthetic accounts:

- **Account A:** sender and challenger.
- **Account B:** recipient and opponent.

Use synthetic usernames and reserved non-real email addresses. Record only synthetic account labels/IDs in test evidence. A third synthetic account may be used for negative access tests.

## Test cases

### 1. Authentication and isolation

- [ ] A sees only A's requests, friends, blocks, and game sessions.
- [ ] B sees only B's corresponding records.
- [ ] Forged, stale, or mismatched account IDs are rejected; server-side identity is authoritative.
- [ ] Revoked/expired sessions cannot access NeuroSocial actions.
- [ ] Journal, Private Healing, Private Vault, and private AI content never appears in NeuroSocial or game payloads.

### 2. Discovery and preferences

- [ ] B is not discoverable while discovery is off (default).
- [ ] After B opts in, A can find B.
- [ ] When B disables incoming requests, A cannot send a request.
- [ ] When B disables discovery again, B disappears from search.
- [ ] Search enforces 2–64 characters and a maximum result limit.
- [ ] SQL wildcard characters are treated literally and cannot enumerate accounts.

### 3. Friend request lifecycle

- [ ] A sends a request; it appears as outgoing for A and incoming for B.
- [ ] B accepts; both accounts see the friendship.
- [ ] On a fresh request, B declines; no friendship is created.
- [ ] On a fresh request, A cancels; B can no longer accept it.
- [ ] B cannot accept/decline a request addressed to another account.
- [ ] Reverse/duplicate pending requests, self-requests, inactive recipients, and requests across a block are rejected.
- [ ] Daily request limit is enforced.

### 4. Removal, blocking, and reporting

- [ ] Removing a friendship removes it from both accounts.
- [ ] Blocking removes the friendship and cancels pending requests in either direction.
- [ ] Blocked accounts cannot discover or send requests to each other.
- [ ] Muting a member hides discovery and pending requests in both directions without deleting an existing friendship.
- [ ] Unmuting restores eligible discovery/request behavior; it does not automatically recreate cancelled requests.
- [ ] Muted accounts list and unmute action are private to the account that created the mute.
- [ ] Block list is visible only to its owner; unblock removes only that owner's block.
- [ ] Reports accept only the allowed categories and details within 500 characters.
- [ ] Self-reports, invalid categories, oversized details, and daily-limit overflow are rejected.
- [ ] Report details are not exposed to the reported account.
- [ ] Only a separately allowlisted moderator database login can list pending reports or change a report status.
- [ ] Report review outcomes (reviewed, dismissed, actioned) require a rationale and append an immutable audit event.
- [ ] Audit insertion failure rolls back the report status change; duplicate or already-reviewed reports cannot be changed again.

### 5. Friend mini-games

- [ ] A cannot challenge a non-friend.
- [ ] A creates a Memory challenge for B; only A and B can access it.
- [ ] B cannot see challenge details before accepting.
- [ ] B accepts and submits an answer; server-side scoring is recorded.
- [ ] A submits an answer; each participant can submit only once.
- [ ] Attention challenge does not leak the target position before submission.
- [ ] A non-participant cannot read a session or submit an answer.
- [ ] Removing the friendship during an active challenge revokes access according to fail-closed behavior.
- [ ] Invalid answers, duplicate submissions, declined challenges, and legacy shared sessions fail safely.
- [ ] UI clearly says mini-games are casual play, not cognitive or clinical assessments.

### 6. Persistence and regression

- [ ] Complete a request and game workflow, restart/redeploy staging, and verify records persist in the separate durable database.
- [ ] Restore a staging backup to a disposable database and verify integrity and expected synthetic records.
- [ ] CI passes for the exact tested commit.
- [ ] Recheck login/logout, account switching, Private Healing, Private Vault, Ask Ayna, and Research Library for regressions.
- [ ] No credentials, tokens, real user data, or database snapshots are committed.

## Evidence

Record the exact staging URL and commit SHA, test ID, Pass/Fail/Blocked, synthetic account labels, timestamp, and concise observation. Sanitize errors. Never attach secrets, database dumps, private messages, or personal records.

## Exit criteria

Describe NeuroSocial as **working in staging** only after entry criteria and applicable tests pass on the hosted staging app with isolated durable storage. Unit tests alone are not end-to-end evidence.

Any cross-account access, private-data exposure, forged-identity acceptance, blocked-user access, or unauthorized report/game access is a release blocker. Production remains on HOLD until the broader release gates pass and the owner explicitly approves a separate release.
