# Staff-table referential-integrity migration plan

Status: **planning only — not an executable migration**  
Branch: `recovery-platform-development`  
Reviewed: 2026-12-22

## Why this needs a controlled migration

The application’s canonical `users.id` column is declared `TEXT PRIMARY KEY` in `initialize_database()`. The current staff-table declarations in `initialize_staff_tables()` use INTEGER affinity for account references:

- `staff_members.user_id INTEGER NOT NULL UNIQUE`
- `staff_tasks.assigned_to INTEGER`
- `staff_tasks.created_by INTEGER`
- `research_projects.created_by INTEGER`

Those four columns currently have no declared foreign-key constraints. The app’s SQLite connection enables `PRAGMA foreign_keys = ON`, but SQLite only enforces constraints that are actually declared.

The existing compatibility tests demonstrate that non-numeric text IDs can still be stored and joined under SQLite’s dynamic typing. They do **not** prove referential integrity, and they do not inspect a deployed database.

## Scope and proposed target

A future schema version should use TEXT for every account-ID reference and declare explicit foreign keys to `users(id)`:

| Table.column | Proposed parent | Required decision |
|---|---|---|
| `staff_members.user_id` | `users(id)` | Preserve UNIQUE; choose deletion policy |
| `staff_tasks.assigned_to` | `users(id)` | Nullable assignment; choose deletion policy |
| `staff_tasks.created_by` | `users(id)` | Nullable creator; choose deletion policy |
| `research_projects.created_by` | `users(id)` | Nullable creator; choose deletion policy |

Do not assume `ON DELETE CASCADE` is appropriate: task and project attribution may need to survive account deactivation or later account-retention workflows. Deactivation should remain a status change, not a row deletion. Confirm the retention and permanent-deletion policy before selecting `RESTRICT`, `SET NULL`, or `CASCADE`.

## Required read-only preflight on the actual database

Run these against the exact database file used by the deployment, during a controlled maintenance window. Do not substitute an empty local database.

1. Confirm the database path/configuration and take a verified SQLite backup using the SQLite backup API (especially if WAL mode is active).
2. Capture the existing table definitions and indexes:
   - `SELECT sql FROM sqlite_master WHERE type='table' AND name IN ('users','staff_members','staff_tasks','research_projects');`
   - `PRAGMA table_info(users);`
   - `PRAGMA table_info(staff_members);`
   - `PRAGMA table_info(staff_tasks);`
   - `PRAGMA table_info(research_projects);`
   - `PRAGMA foreign_key_list(staff_members);`
   - `PRAGMA foreign_key_list(staff_tasks);`
   - `PRAGMA foreign_key_list(research_projects);`
3. Count orphan references before changing anything:
   - staff members: `staff_members.user_id` with no matching `users.id`
   - task assignees: non-NULL `staff_tasks.assigned_to` with no matching `users.id`
   - task creators: non-NULL `staff_tasks.created_by` with no matching `users.id`
   - project creators: non-NULL `research_projects.created_by` with no matching `users.id`
4. Separately report task assignments whose user exists but has no staff row. These may be historical assignments; do not automatically delete or rewrite them.
5. Check whether converting old INTEGER-affinity values to TEXT would alter identifiers or cause collisions. Compare every stored reference against the canonical `users.id` value, and review numeric-looking IDs with leading zeroes explicitly.
6. Record row counts, NULL counts, distinct reference counts, indexes, triggers, and the output of `PRAGMA foreign_key_check`.

## Migration guardrails

- Abort if the backup cannot be opened and verified.
- Abort if any orphan, ambiguous identifier, unexpected schema, or unexplained row-count difference is found.
- Do not run DDL from `initialize_staff_tables()` as a migration; `CREATE TABLE IF NOT EXISTS` will not retrofit foreign keys or change column affinity.
- Do not rebuild tables at app startup. Use a separately reviewed, versioned migration with a maintenance window and an explicit rollback/restore procedure.
- SQLite table rebuilds must account for indexes, triggers, constraints, and foreign-key enforcement state. Validate the rebuilt database with `PRAGMA foreign_key_check` and application-level read/write tests before reopening service.
- Preserve staff audit history. Do not cascade-delete audit records as a side effect of staff/account cleanup.

## Current conclusion

No production database file or live deployed records were available during this source review. Therefore no orphan count, migration readiness, or production data integrity claim can be made. No schema migration has been applied. The immediate code-level staff authorization race fixes are separate from this outstanding data-integrity work.
