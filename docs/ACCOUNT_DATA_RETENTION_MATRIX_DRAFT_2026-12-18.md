# NeuroLens Main-App Data Retention Matrix — Draft

**Status:** Design draft for owner/legal/accounting review. This is not an approved retention schedule and does not authorize deletion.

## Scope

This draft covers the SQLite database initialized by the main `app.py` application. Separate feature modules, external services, hosting backups, payment providers, and any remote database require their own inventory before a complete retention promise can be made.

No retention period is assigned here. Durations must be approved against applicable law, contractual obligations, safeguarding needs, accounting requirements, and actual deployment architecture.

## Proposed data handling

| Data category | Main-app tables / fields | Proposed handling pending approval | Important safeguard |
|---|---|---|---|
| Account identity | `users` (id, username, email, display_name, role, created_at, active) | Export to account holder; on approved closure, assess deletion or pseudonymization of direct identifiers | Never include password hash or salt in exports or owner reports |
| Account preferences | `user_settings` | Export; normally remove with account closure unless a documented operational need remains | User-scoped access |
| AI conversation content | `ai_conversations`, `ai_messages` | Export; assess deletion or de-identification at closure | Do not expose to other users or professionals by default |
| Cognitive challenge results | `challenge_results` | Export; assess deletion or de-identification at closure | Treat as personal self-report/usage data, not a clinical measurement |
| Private journal | `journal_entries.encrypted_content` | Export only as stored ciphertext until a verified, user-compatible decryption/export path exists; define key lifecycle separately | Do not imply ciphertext is a readable journal backup |
| Research bookmarks | `research_bookmarks` | Export; normally remove with account closure | Keep user-scoped |
| Appointment requests | `appointment_requests` | Export; define retention for pending, cancelled, and completed requests with operational/legal review | Do not erase records needed to resolve active appointments or disputes without a process |
| Security/audit history | `audit_logs` | Retain only minimum necessary security evidence; define access, pseudonymization, and expiry | Avoid indefinite retention of direct identifiers without an approved purpose |
| Deletion request metadata | `main_account_deletion_requests` | Retain request/cancellation state for a defined review and accountability period | Request intake is not deletion |
| Owner review acknowledgement | `main_account_deletion_reviews` | Retain minimal reviewer/request metadata only for an approved accountability period | Acknowledgement does not approve or execute deletion |

## Required decisions before implementation

1. Confirm the full database and service inventory, including separate module databases and remote stores.
2. Assign a purpose and owner to each data category.
3. Have qualified legal/accounting reviewers determine applicable retention obligations and approved durations.
4. Define what happens to active appointments, complaints, refunds, payment events, invoices, consent evidence, and safeguarding records.
5. Define pseudonymization standards, including whether identifiers can be re-linked and who may hold that mapping.
6. Document backup frequency, backup expiry, restore behavior, and how deletion requests are replayed after restore.
7. Inventory external providers and define provider-specific export/deletion procedures.
8. Publish clear user-facing language distinguishing active-system deletion, retained records, and backup expiry.

## Current implementation boundary

The main-app account export provides an account-scoped JSON download for an allowlist of main-app tables. It excludes password hashes and salts. Journal content is included only in its stored encrypted form. It does not claim to cover separate modules, external providers, backups, or every NeuroLens data store.

The deletion request flow records and allows cancellation of a request. The owner review panel records a fixed acknowledgement that retention review is required. It does not approve, execute, anonymize, or erase data.

**Release rule:** Do not implement a deletion executor or promise complete erasure until this matrix is approved, all stores are inventoried, and export/deletion/retention tests cover the actual deployment.
