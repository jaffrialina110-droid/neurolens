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
| Journal entries | Deny | Own encrypted records only | No routine owner-dashboard access; controlled recovery only | A cannot read/overwrite/delete B's ciphertext |\n| Personal Healing entries | Deny | Own encrypted records only; keep separate from journal and Phase 1 plaintext schemas | No routine owner-dashboard access; controlled recovery only | A cannot read/overwrite/delete B's reflections or bypass the private lock |\n| Encrypted eBook chapters | Deny | Own chapters and encrypted metadata only | Restricted migration/maintenance access; no broad content access | A cannot read/delete B's chapters; wrong-key and migration failures expose no plaintext |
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


## Additional schema families — policy design only

The following source families were identified in the reconciliation audit. Their inclusion here is **not** evidence that they are deployed, connected to Supabase, or reachable from the active app. Do not create tables or enable policies from this section until the relevant module is wired, the exact schema is reconciled, and its own tests pass.

### Personal Healing and encrypted eBook data
- `personal_healing_entries`: treat as highly private user-owned content. Deny anonymous access; allow only the authenticated owner through the reviewed encrypted-record interface. Do not expose content to Owner Dashboard, staff, analytics, or AI training by default.
- `ebook_chapters`: owner-only access to chapter records and encrypted title/category metadata. Preserve existing ciphertext and encryption metadata during any migration. A wrong key, failed metadata migration, or missing key must fail closed; never fall back to exposing legacy plaintext.
- Keep both separate from the isolated Phase 1 `journal_entries` plaintext schema and from the active legacy encrypted `journal_entries` table. Similar names do not imply compatible data or ownership models.

### NeuroSocial — currently isolated / unwired
| Table | Anonymous | Authenticated user | Server-side transition rules | Required negative tests |
|---|---|---|---|---|
| `friend_request_preferences` | Deny | Own preferences only; discovery opt-in must be explicit | Validate allowed preference fields | A cannot read/change B's discovery settings |
| `friend_requests` | Deny | Requester/recipient may see only their own side | Enforce valid pending → accepted/declined/cancelled transitions; recipient-only accept/decline | A cannot forge requester/recipient, accept a request not addressed to A, or replay a terminal transition |
| `friend_request_events` | Deny | No direct client access | Rate-limited server-only event writes | Users cannot enumerate event history or bypass request throttling |
| `friend_reports` | Deny | Reporter may see only a minimal own submission status | Report contents and moderation fields restricted to authorized reviewers | Reported user cannot read reporter identity/details or alter moderation state |
| `friendships` | Deny | Either participant may see the relationship | Create/remove only through validated request flows | A cannot create a friendship with B by direct insert or inspect unrelated pairs |
| `friend_blocks` | Deny | Blocker manages own block list only | Validate blocker identity and block/unblock transitions | Blocked user cannot enumerate blockers or remove another user's block |
| `friend_game_sessions` | Deny | Only challenger/opponent may access a session | Validate participants, game state, turn order, and allowed answer transitions | A cannot join, read, or alter a game between B and C |

Additional NeuroSocial rules:
- Do not expose friend-request event logs, reports, internal moderation notes, or abuse signals through general profile APIs.
- Apply server-side rate limits to discovery, requests, reports, invites, and game creation.
- Blocking must prevent further unwanted requests and relevant interactions without revealing private block-list membership.
- A report submission is not proof of moderation review or resolution.
- Add two-account and three-account adversarial tests before wiring the module into the app.

### Separate Phase 1 SQLite identity family — excluded from legacy migration
- `modules/storage.py` defines a separate INTEGER-ID schema. It is not interchangeable with the active legacy TEXT-ID database.
- Its `users`, `user_profiles`, `posts`, `comments`, `reactions`, `journal_entries`, `appointments`, `activity_log`, and `research_notes` require an independent ownership and exposure review if ever exposed through a Data API.
- Do not join or migrate these records by numeric coercion, matching email alone, or assuming that similarly named tables have the same meaning.
- Before any integration, define a separately reviewed identity mapping, clarify whether Phase 1 journal content is plaintext, and add table-by-table two-user isolation tests.

### Additional acceptance tests
1. For Personal Healing and eBook data, prove owner-only access, wrong-key fail-closed behavior, encrypted metadata integrity, and no plaintext fallback.
2. For NeuroSocial, use at least three synthetic accounts to test request state transitions, pairwise friendship visibility, block privacy, report confidentiality, and game participant isolation.
3. For Phase 1 tables, prove that anonymous access is denied and one synthetic user cannot read or mutate another user's records; do not reuse legacy-schema tests as proof.
4. After backup/restore, rerun the applicable RLS, grants, ownership, and encrypted-data tests. A restored database is not accepted solely because row counts match.

## Release gate

**HOLD.** This matrix does not mean RLS is enabled or tested. No hosted database, SQL migration, policy, credential, account link, or user-data copy has been created by this document. Keep legacy SQLite, main, and live deployment unchanged until synthetic staging tests and explicit owner acceptance pass.