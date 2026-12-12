# NeuroSocial PostgreSQL backup and restore rehearsal

**Status: procedure only; no hosted backup or restore has been performed.** This document defines a provider-neutral rehearsal for an approved, isolated staging database. It is not evidence of backup coverage, point-in-time recovery, or production readiness.

## Safety prerequisites

- Obtain written approval for the exact staging provider project, database, region, owner, backup destination, and restore destination.
- Use a newly created, empty restore target in the same approved staging boundary. Never restore into production, the live app database, or a database containing real user records.
- Use synthetic test accounts and synthetic social/identity records only. Do not export production users, private journey/journal content, credentials, or secrets into the rehearsal.
- Confirm the PostgreSQL server and client major-version compatibility and the provider's supported backup/restore method.
- Store credentials in the provider secret manager or a protected PGPASSFILE with owner-only permissions. Do not put passwords in command arguments, shell history, logs, tickets, or this document.
- Record approver, operator, UTC start/end, provider project identifier, database identifiers, PostgreSQL versions, backup identifier, and result. Do not record credentials or personal data.

## 1. Define recovery objectives before testing

The data owner and service owner must approve:
- Recovery Point Objective (RPO): maximum acceptable data loss.
- Recovery Time Objective (RTO): maximum acceptable service restoration time.
- Backup frequency, retention period, encryption/key ownership, geographic location, and deletion schedule.
- Whether provider-managed automated backups, point-in-time recovery (PITR), logical exports, or a combination are required.
- Who can create, read, restore, and delete backups, and how access is audited.

Do not invent or assume RPO/RTO values. If they are not approved, stop before the rehearsal.

## 2. Prepare synthetic staging data

1. Provision the approved empty staging database and apply migrations 001–009 using the migration runbook.
2. Configure the reviewed non-login migration owner, dedicated runtime login, and dedicated identity-administrator login. Apply and execute the complete least-privilege security gate.
3. Create only synthetic accounts and test records.
4. Record baseline counts for the expected NeuroSocial tables, migration versions/checksums, constraints, indexes, role memberships, ownership, grants, and append-only audit trigger state.
5. Confirm no real-user or private-journal data exists in the database.

## 3. Create and verify a backup

Use the provider's documented backup/PITR mechanism where available. If a logical PostgreSQL export is approved, use a protected workstation and a protected password file; inject connection settings through the approved secret manager.

Example command shape (replace every placeholder with the approved staging values; do not paste credentials):

~~~sh
pg_dump --format=custom --no-owner --no-acl \
  --host="$PGHOST" --port="$PGPORT" --username="$PGUSER" \
  --dbname="$PGDATABASE" --file="$BACKUP_FILE"
~~~

Then:
- Confirm the command exit status is successful.
- Confirm the backup file exists, has a plausible non-zero size, and is readable by the authorized restore operator.
- Generate and record a cryptographic checksum (for example, SHA-256) without exposing backup contents.
- Confirm encryption at rest and in transit, backup access restrictions, retention, and deletion policy.
- Store the backup identifier, checksum, timestamp, PostgreSQL version, and schema/migration checksum in the rehearsal record.
- Never upload a database dump to a public repository, chat, or unapproved file-sharing service.

A successful export or provider snapshot is not proof that a restore will work.

## 4. Restore into a separate empty target

1. Provision a second empty database in the approved staging boundary. Verify its project, host, database name, owner, network policy, and backup destination independently.
2. Confirm the target is not production and contains no valuable data.
3. For an approved logical custom-format export, inspect its archive listing before restore:

~~~sh
pg_restore --list "$BACKUP_FILE"
~~~

4. Restore with the provider-approved method. Example logical restore command shape:

~~~sh
pg_restore --exit-on-error --no-owner --no-acl \
  --host="$RESTORE_PGHOST" --port="$RESTORE_PGPORT" \
  --username="$RESTORE_PGUSER" --dbname="$RESTORE_PGDATABASE" \
  "$BACKUP_FILE"
~~~

5. Do not restore ownership or ACLs blindly. Recreate and review the dedicated roles and grants through the approved DBA procedure. Verify schema/object owners and role memberships before allowing any application connection.
6. Keep the restored target isolated from the live app. Do not point Streamlit or any user-facing service at it during this rehearsal.

Provider-managed PITR must be rehearsed using the provider's supported recovery workflow and a timestamp inside the approved retention window. Record the selected recovery point and verify the restored database is a separate target.

## 5. Validate the restored database

Compare the restored target with the recorded baseline:
- Expected schemas, tables, indexes, constraints, foreign keys, and migration versions/checksums.
- Synthetic account and NeuroSocial row counts, including identity links, admin allowlist, audit events, friend requests, friendships, blocks, mutes, reports, and game sessions.
- Identity-link active/revoked state and audit event ordering.
- Append-only audit trigger existence, enabled state, SECURITY DEFINER function ownership/search_path, function EXECUTE grants, and absence of direct moderator table/sequence privileges.
- Schema ownership, object ownership, role attributes, direct/transitive role memberships, global and schema-specific default privileges, and effective runtime/admin grants.
- Runtime role cannot write identity links or read the admin allowlist/audit table; admin role cannot modify audit rows or read broad/private user data.
- Synthetic account isolation, friend/block/mute behavior, and game-session authorization using the two-account test plan.
- Application-facing connection settings remain unset; the restore rehearsal must not wire the app to this database.

Any unexplained difference is a failed rehearsal. Do not repair it by weakening security gates or manually editing audit history.

## 6. Measure and record the rehearsal

Record:
- Backup creation start/end and duration.
- Restore start/end and duration.
- Backup age/recovery point and whether the approved RPO was met.
- Whether the approved RTO was met.
- Validation results, discrepancies, and remediation owner.
- Backup checksum, database/server versions, migration checksums, and reviewer sign-off.
- Confirmation that the restored database remained isolated and that no production data was copied or changed.

If RPO/RTO is missed, restore validation fails, or isolation is uncertain, mark the rehearsal **failed**, preserve the evidence securely, and stop. Repeat only after an approved corrective plan.

## 7. Cleanup and ongoing controls

- Retain the rehearsal backup and restored database only for the approved test/retention period.
- Have the authorized operator securely delete temporary exports and destroy the restored test database after sign-off, following provider retention behavior.
- Verify deletion requests and backup expiry through provider audit records; do not claim immediate physical erasure if provider backup retention delays it.
- Schedule recurring restore rehearsals and access reviews at a frequency approved by the data owner.
- Rehearse restore after schema migrations and material changes to encryption, roles, or provider configuration.

## Exit criteria

The rehearsal passes only when the correct staging backup is restored into a separate isolated target, all baseline/security/two-account validations pass, approved RPO/RTO are met, cleanup is evidenced, and an authorized reviewer signs off.

**No hosted staging backup, restore, PITR, or RPO/RTO result is currently verified.** App integration remains blocked until provider selection, isolated credentials, identity mapping, security gate, backup/restore proof, and two-account acceptance are all approved.
