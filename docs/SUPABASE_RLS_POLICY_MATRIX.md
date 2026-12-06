# NeuroLens Supabase RLS Policy Matrix

**Status:** design and review artifact only. No SQL has been applied and no Supabase project is connected.
**Branch:** neurolens-staging-preview

## Schema reconciliation

See [SUPABASE_RLS_SCHEMA_RECONCILIATION.md](SUPABASE_RLS_SCHEMA_RECONCILIATION.md) for the source-level schema-family inventory, unresolved declarations, and release blockers. This is a documentation link only; it does not authorize migration or deployment.

## Global security invariants
1. Enable Row Level Security on every table exposed through the Supabase Data API.
2. Default deny: no table is accessible until an explicit policy and required grants are reviewed.
3. User-owned records are scoped to the authenticated Supabase subject, never a client-supplied legacy ID, email, username, or profile field.
4. Only the trusted server-side account-linking process may create or change the Auth UUID ↔ legacy TEXT ID mapping.
5. Never expose service-role credentials to browsers, client state, repository files, logs, or chat. Service-role operations bypass RLS and require explicit server-side ownership checks.
6. No broad owner/admin bypass policy. Staff privileges must be evaluated server-side using persisted role permissions and an audited allowlist.
7. Private vault verifier and wrapped-key material must not be selectable through ordinary profile, dashboard, or general user-data APIs.
8. Any unauthenticated operation must be explicitly justified and limited to non-sensitive public content.

## Policy matrix

| Data category / legacy source | Anonymous | Authenticated user | Elevated/server access | Required negative tests |
|---|---|---|---|---|
| Account mapping | Deny | No direct table access; mapping is not client writable/readable | Narrow server-side account-linking function only | Cannot enumerate mappings, forge legacy ID, or relink another account |
| User profile | Deny | Own approved profile fields only | Server-managed role/status changes | A cannot read/change B; no self-promotion or reactivation |
| Preferences | Deny | Own settings only | Server maintenance if required | A cannot read/write B's settings |
| AI conversations/messages | Deny | Own conversations; verify conversation ownership on every message operation | Restricted, separately approved and audited access only | A cannot enumerate/read/append/delete B's conversation |
| Cognitive challenge results | Deny | Own results only | De-identified aggregate access only after approval | A cannot read or mutate B's results |
| Research bookmarks | Deny | Own bookmarks only | No routine elevated access | A cannot read/update/delete B's bookmarks |
| Appointments/consultation requests | Deny | Own requests only; minimize sensitive fields | Specifically authorized, audited operations only | A cannot read/change B's contact, purpose, message, payment or status |
| Journal / Personal Healing | Deny | Own encrypted records only | No routine owner-dashboard access; controlled recovery only | A cannot read/overwrite/delete B's ciphertext |
| Vault verifier/recovery/wrapped-key data | Deny | No broad table access; narrowly scoped security-reviewed flow | Restricted server-side vault operations only | Cannot enumerate verifier data, fetch B's key, or bypass lockout |
| Login throttles and audit logs | Deny | No direct operational-record access | Server-side security functions; separately authorized audit readers | Cannot inspect others' login identifiers, lockouts, or internal logs |
| Staff directory/tasks/projects | Deny unless an approved public subset exists | Staff sees only permitted metadata and assigned work | Role-based server checks | Forged staff ID/role cannot reveal or mutate others' tasks |
| Global configuration/extension registry | Deny by default | Read only approved non-secret configuration | Server-only writes | Cannot change feature flags, secrets, or extension configuration |
| Learning/catalog content | Only approved published fields | Read published content | Server-only publishing | Draft/unpublished and admin fields remain hidden |

## Ownership model to validate

For a normal user-owned PostgreSQL table, proposed canonical ownership is owner_id UUID NOT NULL REFERENCES auth.users(id).
- SELECT: authenticated subject equals owner_id.
- INSERT: authenticated subject must equal the new row's owner_id.
- UPDATE: existing and resulting row must remain owned by the authenticated subject.
- DELETE: authenticated subject equals owner_id, only where deletion is an approved user capability.

This is a policy design pattern, not executable SQL. Reconcile actual legacy schema, foreign keys, RPC boundaries, and required operations before authoring migrations.

## Special treatment
- Identity map: private; unique on both Auth UUID and legacy text ID; no client insert/update/delete; never match accounts by email alone.
- Private vault: verifier and wrapped-key data stay outside normal profile queries; no broad SELECT grant; recovery enforces ownership, rate limits, lockout, and key continuity.
- AI history and journal: private user content, not owner-dashboard analytics; no plaintext content in logs, audit events, exports, or test output.
- Appointments: review contact/payment fields individually; no blanket staff access.
- Staff operations: role and assignment checks use trusted persisted records, not submitted role names or IDs.

## Required tests before hosted staging cutover
Use two synthetic accounts, A and B:
1. Anonymous SELECT/INSERT/UPDATE/DELETE is denied.
2. A can perform only approved operations on A's rows.
3. A cannot SELECT B's rows, including by guessing UUIDs or legacy IDs.
4. A cannot INSERT a row owned by B.
5. A cannot UPDATE a row to transfer ownership from A to B.
6. A cannot DELETE B's rows.
7. A cannot invoke privileged staff, vault, or account-linking functions by changing parameters.
8. Inactive/revoked accounts lose access after token/session revocation.
9. Elevated server operations enforce ownership and role checks independently of RLS.
10. Backup/restore preserves policies and two-account isolation.

Tests must run against a local disposable Supabase stack or separate synthetic-data staging project, never production.

## Open decisions
- Confirm final target schema and ownership columns table by table.
- Decide which learning/catalog fields, if any, are intentionally public.
- Define appointment support workflow and minimum staff visibility.
- Define server-side account-linking and vault recovery functions.
- Confirm role source, revocation semantics, audit retention, and deletion/export requirements.
- Review every grant and policy against actual Data API exposure settings before applying migrations.

## Release gate

**HOLD.** This matrix does not mean RLS is enabled or tested. No hosted database, SQL migration, policy, credential, account link, or user-data copy has been created by this document. Keep legacy SQLite, main, and live deployment unchanged until synthetic staging tests and explicit owner acceptance pass.