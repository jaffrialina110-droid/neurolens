# NeuroSocial Moderator Case Assignment — Design Proposal

**Status:** Proposal only. Not implemented. Requires product/security approval before schema or service changes.
**Scope:** Isolated staging design for friend reports and report appeals. No production access or deployment is authorized.

## Goals

- Route each pending report or appeal to one accountable active moderator.
- Keep moderator access limited to assigned cases.
- Preserve the rule that a moderator cannot review a case involving their own account.
- Record assignment and reassignment history without overwriting prior audit events.
- Prevent two moderators from claiming or reviewing the same case concurrently.

## Recommended assignment model

Use a dedicated assignment table with a typed case reference rather than adding nullable assignment columns to two operational tables.

Suggested fields:

- `id`: opaque assignment record identifier.
- `case_type`: constrained to `report` or `appeal`.
- `case_id`: opaque identifier of the report or appeal.
- `assignee_id`: active moderator user ID.
- `assigned_by_id`: owner/admin user ID who made the assignment.
- `status`: `active` or `released`.
- `created_at`, `released_at`: server-generated timestamps.

Enforce at most one active assignment per case with a partial unique index on `(case_type, case_id)` where status is active. Validate the referenced case exists and is still pending inside the same transaction; a polymorphic case reference cannot be protected by a conventional single foreign key, so service-level checks and tests are mandatory.

Keep assignment history append-only in a separate event table. Events should capture case type/ID, actor, previous assignee, new assignee, action (assigned, reassigned, released), reason code, and timestamp. Do not store unnecessary personal details in audit events.

## Authorization policy

1. Only an active owner/admin may create, reassign, or release assignments.
2. The assignee must be an active staff member whose persisted role is moderator. Re-check this inside the write transaction.
3. Moderators may read and act only on cases actively assigned to them. They must not see other moderators' assigned cases or full unassigned queues.
4. Owner/admin may view all cases and assignment history, but the existing self-involvement prohibition still prevents them from reviewing a report or appeal involving their own account.
5. A revoked/deactivated moderator immediately loses access. Their open assignments become visible to owner/admin for reassignment; do not silently transfer them.
6. Every read and write must derive actor identity from the server-created authenticated context, never a client-supplied user ID or role.

## Conflict-of-interest checks

Before assigning and again before review, reject an assignee who is the reporter, reported account, appellant, or otherwise a named participant in that case. Keep the existing runtime self-involvement checks as a second enforcement layer.

Do not allow a moderator to assign cases to themselves. Do not permit reassignment to bypass conflict checks.

## Transaction and concurrency requirements

- Assignment, assignment-event insertion, and case-pending validation must be atomic.
- Reassignment must release the old active assignment and create the new assignment/event in one transaction.
- Assignment operations must use conditional updates or equivalent locking so concurrent admins cannot create two active assignments.
- Review must re-check current assignment, active staff status, case status, and conflict-of-interest inside the same write transaction that changes the case and writes its moderation event.
- If an assignment is revoked while a review is in progress, only one transaction may win; the other must fail closed.

## Queue visibility

- Moderator queue: only pending cases assigned to the current moderator and not involving that moderator.
- Owner/admin queue: pending assigned and unassigned cases, with assignee and assignment status.
- Revoked moderator queue: no access.
- Assignment history: moderators see only events for cases assigned to them while they were assignee, subject to a defined retention/privacy policy; owner/admin see full history.

## Product decisions required before implementation

- Whether owner/admin manual assignment is mandatory (recommended for first version) or moderators may claim from an unassigned pool.
- Whether report and appeal assignments are independent (recommended) or appeals must go to a different reviewer from the original report moderator.
- Whether reassignment requires a reason code and which controlled reason codes are allowed.
- Whether any emergency override exists. Recommendation: no override that bypasses conflict-of-interest or active-staff checks.

## Required tests

- Only owner/admin can assign, reassign, or release.
- Inactive, revoked, non-moderator, self, and case-involved assignees are rejected.
- Moderator sees only assigned pending cases and cannot fetch another moderator's case by ID.
- Owner/admin can see assigned and unassigned cases.
- Reassignment is atomic and preserves append-only history.
- Duplicate active assignments and concurrent assignment races fail safely.
- Reassignment/revocation during review cannot authorize a stale reviewer.
- Closed cases cannot be assigned; pending cases cannot be reviewed by an unassigned moderator.
- Report and appeal assignments are independently scoped if that model is approved.

## Release gate

Do not implement the schema or change moderator queue/review authorization until the product decisions above are approved. Do not connect this design to `app.py`, run a production migration, or deploy it as part of this proposal.
