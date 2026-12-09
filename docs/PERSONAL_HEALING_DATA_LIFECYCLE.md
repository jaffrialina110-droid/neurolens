# Personal Healing data lifecycle (staging review)

Status: implementation review; hosted staging and durable-storage verification remain blocked.

## Current behavior observed in the legacy application

- Personal Healing check-ins and reflections are encrypted before insertion into `personal_healing_entries`.
- Reads are scoped to the authenticated user's ID and are available only while the private vault is unlocked.
- Locking the vault clears the in-memory master key and transient Personal Healing form/cache values.
- Logout, account switching, password change, and forced session revocation invoke account-scoped cleanup and vault locking.
- A user can permanently delete an individual saved check-in or reflection after explicit confirmation. The deletion query includes both the record ID and authenticated user ID, and the code verifies ownership before deleting.
- The current page reads at most the newest 100 records; this is a display/read limit, not a retention or deletion policy.
- Individual deletion is not proof that copies in backups, snapshots, logs, device memory, or hosted storage have been erased.

## Retention policy: not yet defined

No automatic expiry or scheduled purge policy is currently implemented for Personal Healing records. Do not invent a retention period or silently delete older records. Before production, define and disclose:
1. Whether users choose a retention period or records are retained until user deletion/account closure.
2. What happens to records after account closure, including backup expiry.
3. Backup retention, deletion propagation, and recovery behavior.
4. Any legally required retention or deletion exceptions.
5. Whether a user can export their records before deletion.

## Required verification before release

- Pass runtime tests for vault-lock cleanup, account/logout cleanup, and owner-scoped deletion.
- Verify actual hosted staging behavior across logout, session expiry, account switching, app restart, backup and restore.
- Verify durable database access controls, encryption/key handling, audit coverage, and deletion propagation.
- Confirm private Personal Healing content remains unavailable to Owner Dashboard and staff by default.
- Document the final user-facing retention and deletion policy before accepting real user records.

This document records code-review findings and open decisions; it is not evidence of hosted staging, production deployment, or backup erasure.


## Account closure and orphaned-record review (2026-12-09)

A further source inspection found that the legacy `personal_healing_entries.user_id`
foreign key references `users(id)` without an `ON DELETE CASCADE` action.
No user-facing account-closure/deletion flow was found in the inspected legacy
application source. Therefore account deletion must not be assumed to remove
Personal Healing records, and no account-deletion behavior is claimed here.

Before implementing account closure:
- Define whether closure triggers immediate deletion, a disclosed grace period,
  or a legally required hold.
- Implement an authenticated, re-authorized, transactional deletion workflow
  that explicitly handles Personal Healing records and all other account-owned
  data; do not rely on an assumed cascade.
- Define backup/snapshot expiry and deletion propagation separately.
- Add tests proving one account's closure cannot delete another account's data,
  that partial failures are safely recoverable, and that private content is not
  exposed in audit logs.
- Provide a clear user confirmation and explain irreversible consequences.

No schema or account deletion code was changed during this review.
