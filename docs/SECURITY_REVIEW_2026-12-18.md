# NeuroLens Security Review — 18 December 2026

## Scope
Static source review of the development branch, focusing on payment ledger, account-fee intents, patient consent, recovery check-ins, appointment requests, and owner billing UI. This is not a penetration test, runtime test, legal review, or clinical safety validation.

## Confirmed safeguards
- Recovery check-ins are structured self-reports and query/update/delete operations are scoped by user ID.
- Consent records are scoped to patient and professional IDs; patient revocation updates an audit event.
- Appointment creation and professional responses re-check active appointment-coordination consent and verified/active professional status.
- Payment event processing checks an HMAC signature with constant-time comparison, checks PKR and expected amount, uses a database transaction, and treats duplicate event IDs idempotently.
- Owner billing and refund review UI is rendered inside the owner dashboard section. The app displays an explicit warning that owner dashboard metadata does not replace database-level security.
- No live payment provider adapter or HTTP webhook endpoint is present in the reviewed payment module.

## Findings and required actions

### High priority before real payments
1. **No provider integration boundary deployed.** `verify_and_process_provider_event` is a helper expecting a provider-normalized payload; it is not itself a webhook endpoint and does not prove that an actual provider signature format, event ownership, or provider account configuration is correctly verified. Do not accept real money or mark real invoices paid until a provider-specific adapter, endpoint authentication, raw-body signature verification, replay policy, and end-to-end sandbox tests exist.
2. **Payment and refund lifecycle needs provider-specific reconciliation.** The current prototype supports full refunds only and records a generic provider reference. Before production, map original payment IDs and refund IDs separately, enforce provider/object/amount/currency consistency, prevent over-refunds and multiple refunds, and reconcile asynchronous, out-of-order, failed, and disputed events.
3. **No paid entitlement activation or professional payouts.** Ledger entries are accounting prototypes, not evidence of money movement. Paid plans, consultation payouts, tax handling, chargebacks, and financial reconciliation remain unimplemented.

### High priority before sensitive recovery data sharing
4. **Consent records do not grant or enforce data access.** Consent metadata and audit history exist, but the module explicitly does not provide recovery-record sharing endpoints. Do not expose recovery records to professionals or staff until every read/write endpoint enforces the exact active consent purpose, expiry, patient identity, professional verification, and revocation state server-side.
5. **No complete account deletion / retention workflow.** Recovery tables use foreign-key cascade declarations, but actual deletion, backup expiry, and retention policy are not implemented end-to-end. Define and test these before collecting sensitive recovery information at scale.
6. **Authorization remains app-route dependent for owner operations.** The owner billing/refund UI is placed in the owner dashboard, but internal review helpers accept IDs and decisions without an actor/role argument. Keep these helpers private to the owner route or add explicit server-side actor authorization before reuse from any other route, API, or background task.

### Medium priority
7. **Recovery data is not application-level encrypted in this module.** It stores structured check-in fields in SQLite. Production deployment needs documented storage encryption, key management, access logging, backup protection, and least-privilege database access.
8. **Consent granting should also require an active professional account.** The reviewed grant function checks that a professional application is marked Verified; appointment eligibility later checks active account state. Align these checks at consent creation and throughout the professional lifecycle.
9. **Operational monitoring is incomplete.** Add alerting for failed signature checks, duplicate/replayed events, repeated authorization denials, unexpected refund states, and database errors without logging sensitive recovery content.

## Test status
Five unit-test files exist for consent, payment ledger, recovery-space privacy, secure appointments, and SQLite configuration. A GitHub Actions workflow was added on the development branch to run `python -m unittest discover -s tests -v`. No workflow run was observed for the workflow-creation commit at review time, and no test pass is claimed.

## Release decision
**Not production-ready for real payments, professional payouts, clinical care, or sensitive recovery-data sharing.** Keep payment-provider integration, paid account activation, record sharing, and production rollout disabled until the findings above are addressed and tested.
