# NeuroLens Staff Authorization Audit — 2026-12-19

**Branch:** `recovery-platform-development`  
**Pull request:** #5 (draft; base: `main`)  
**Method:** Static inspection of the current branch's `app.py` and focused authorization tests. This is not a runtime security assessment or production certification.

## Scope reviewed

- Owner identity verification
- Staff role-to-permission matrix
- Role assignment
- Staff directory and project reads
- Task creation and status updates
- Research project creation and updates
- Staff and project audit-history readers
- Focused authorization tests added in this branch

## Controls observed

1. `is_neurolens_owner()` fails closed when the configured owner email is absent, the cached user identity and session user ID differ, the account is inactive/missing in the database, or database access fails.
2. `staff_has_permission()` derives the role from the active staff record and fails closed for missing or unrecognized roles.
3. Staff directory and project readers bind the requested user ID to the authenticated session identity and check the relevant permission before querying.
4. Non-Admin task status changes are scoped to tasks assigned to that user. The Admin path can update any staff task.
5. Project create/update functions validate fields, require `manage_projects`, and use a shared write-plus-audit transaction helper.
6. Role assignment is restricted to the configured owner, checks the actor identity against the session, validates the role against the allowlist, and checks that the target account is active.
7. Audit readers restrict returned event types and clamp the requested result limit.

## Findings and required decisions

### 1. No staff revocation/deactivation path found

The reviewed `app.py` contains owner-controlled role assignment/upsert, but no staff deactivation, removal, or role-revocation function was found. The staff table has a `status` field and read queries filter for active records, so a carefully designed deactivation operation appears feasible, but it has not been implemented or tested.

**Required:** add an owner-only, session-bound deactivation/reactivation operation; preserve historical audit evidence; prevent self-lockout or accidental owner deactivation; and test that a deactivated member immediately loses access to all staff read/write functions.

### 2. `manage_staff` permission is declared but no matching workflow was found

The Admin role includes `manage_staff`, while the reviewed Staff Workspace Team tab only displays the staff directory. Role assignment is separately restricted to the configured owner. No corresponding Admin staff-management action was found in the inspected workspace.

**Required:** either implement a deliberately scoped Admin workflow with explicit owner-only boundaries, or remove the unused permission so the matrix accurately represents available capabilities. Do not weaken owner-only role assignment merely to make the permission appear functional.

### 3. Audit-history authorization is coupled to `manage_projects`

Both general staff audit history and research-project audit history currently require `manage_projects`. This means audit access is implicitly coupled to project-management authority rather than a distinct audit-read capability. The current matrix limits that permission to Admin, but the coupling may become unsafe or confusing if roles evolve.

**Required:** define whether audit history is owner-only or Admin-readable. Prefer a dedicated `view_staff_audit` permission (or an explicit owner-only check) and add tests proving that project viewers/editors cannot infer staff activity unless intentionally authorized.

### 4. Staff ID column type differs from the main account model

The main application user IDs are text identifiers, while `staff_members.user_id` is declared as `INTEGER`. SQLite's dynamic typing may allow some text values to be stored, but this mismatch is fragile and there is no declared foreign-key relationship in the inspected schema.

**Required:** verify the actual deployed schema and existing values before planning a migration. Use a text-compatible key for the canonical account ID, add appropriate referential constraints only through a tested migration, and cover text-ID account creation, lookup, role assignment, deactivation and deletion behavior.

### 5. Authorization tests are useful but do not establish end-to-end security

The new tests extract selected functions from `app.py` with Python AST and execute them against stubs. They cover important fail-closed and permission branches, but they do not launch the complete Streamlit app, exercise real SQLite transactions across the complete route flow, or prove browser/session behavior. No passing CI result for the latest PR #5 revision was confirmed during this audit.

**Required:** run the complete workflow on the latest branch revision, add integration tests against an isolated copy of the main-app schema, and perform manual role-by-role checks in a staging deployment before considering merge.

## Suggested role matrix review

| Role | Current declared permissions | Review note |
|---|---|---|
| Admin | Staff view/manage, task view/create/update, project view/manage | Admin can view broad staff/project data and update any staff task. Role assignment remains owner-only in the reviewed function. |
| Researcher | Task view/update, project view | Can update only assigned tasks; can view research projects. |
| Moderator | Task view/update | Can update only assigned tasks; no project/staff directory access. |
| Support Staff | Task view/update | Same declared permissions as Moderator; confirm whether this is intentional. |

## Release decision

**Keep PR #5 in draft. Do not merge or deploy based on this static audit.** No production database, live staff account, role, audit record, or deployment setting was changed by this audit.

Before release, close the revocation, permission-matrix, audit-access, ID-type, integration-test and staging-validation gaps above.

## Follow-up verification — 2026-12-19

A deeper schema check confirmed that the mismatch in Finding 4 is not merely a comment-level concern:

- The canonical `users.id` column is declared `TEXT PRIMARY KEY` in `initialize_database()`.
- The staff schema declares `staff_members.user_id INTEGER NOT NULL UNIQUE`.
- The staff task schema also declares `assigned_to INTEGER` and `created_by INTEGER`, despite the main account identifiers being text.

The existing staff transaction test creates its own simplified in-memory tables and does not load the canonical `users` schema, so it cannot catch this cross-schema type mismatch.

**Implementation hold:** I did not add a deactivation/reactivation write path yet. Doing so before resolving the account-ID type mismatch and defining a tested migration could leave staff rows unfindable or create inconsistent assignments for text IDs. The safe next engineering sequence is: (1) add an isolated integration fixture based on the actual `initialize_database()` schema, (2) migrate staff-related account-ID columns to TEXT with preservation/validation of existing rows, (3) test role assignment and permission lookups using non-numeric text IDs, then (4) implement owner-only deactivate/reactivate operations with atomic audit logging and owner lockout protection.
