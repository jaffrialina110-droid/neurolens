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
