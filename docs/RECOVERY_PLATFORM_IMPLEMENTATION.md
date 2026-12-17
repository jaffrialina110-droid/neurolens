# NeuroLens Recovery Platform — Implementation Plan

## Purpose
Build the recovery-support capabilities as a separate, opt-in product area without disrupting the existing neuroscience learning app. This document is a development baseline, not evidence that the features are implemented or clinically validated.

## Repository baseline checked
- Default branch: `main`.
- Development branch created: `recovery-platform-development`.
- Existing app entry point: `app.py` (large Streamlit application).
- Existing navigation already includes Personal Healing, Private Journal, Ayna AI, Appointments, Payment Demo, Owner Control Center and Staff Workspace.
- Personal Healing already has a self-reflection/check-in experience.
- Private Journal already uses a protected vault flow; do not reuse its private content as recovery analytics.
- Existing appointment requests are pending requests, not a verified marketplace or completed payment flow.
- Existing AI is primarily an educational neuroscience assistant; recovery-specific behavior must be separately scoped and safety-reviewed.
- The current user registration flow and staff roles are not equivalent to verified doctor/therapist/researcher professional accounts.

## Build principles
1. Keep the current learning app working; develop behind a separate navigation entry or feature flag.
2. Recovery participation must be opt-in. Do not silently convert existing users into recovery users.
3. Keep recovery check-ins, journal entries, crisis reports, and consultation records private and purpose-limited.
4. Do not expose private journal text to Ayna AI, professionals, researchers, staff, or community members without a clear, separate user action and consent.
5. Researchers must not receive identifiable recovery data by default. Any future research use requires a separate ethics, consent, governance, and de-identification review.
6. Ayna AI is supportive software, not a clinician. It must not diagnose, prescribe, or delay emergency care.
7. No real payment collection, professional payouts, or commission deductions until a supported payment provider, verified webhook flow, refunds, reconciliation, and legal review are in place.
8. Never claim clinical efficacy or present self-reported check-ins as brain measurements or validated clinical outcomes.

## Implementation sequence

### Phase 0 — Baseline and safety foundation
- Map current authentication, database helpers, encryption, session handling, and feature-flag conventions.
- Identify existing reusable functions and avoid duplicate account or journal systems.
- Add automated tests for account isolation and authorization before adding sensitive recovery records.
- Define data retention, account closure, export, and incident-handling requirements.

### Phase 1 — Private recovery workspace
- Add an opt-in Recovery Space navigation page.
- Add daily self-reported check-ins with clear skip/edit/delete behavior.
- Store only the minimum required fields, scoped to the authenticated user.
- Keep check-ins separate from the encrypted Private Journal.
- Add weekly/monthly summaries only from the user's own check-in records.
- Make all summaries explicitly self-reported, not diagnostic.

### Phase 2 — Recovery plan and storytelling
- Add user-controlled goals and support preferences.
- Add a reviewed library of fictional/composite animated stories; do not imply a story is a real person's testimony unless permission and provenance are documented.
- Add reflection prompts and optional private notes.
- Include clinical/cultural review for recovery-related content.

### Phase 3 — Ayna AI recovery companion
- Separate recovery prompt and knowledge scope from the general neuroscience assistant.
- Require explicit consent before sending any user-entered sensitive text to an external AI provider.
- Use a safety layer and human-professional referral guidance.
- Do not let AI access journal or check-in history unless the user selects and approves specific context.
- Add tests for crisis language, harmful advice, uncertainty, and refusal boundaries.

### Phase 4 — Professional portal
- Create separate professional account types and verification states.
- Verify identity and credentials through appropriate authoritative processes.
- Enforce server-side role and record-level authorization on every professional action.
- Restrict clinical consultation privileges to appropriately qualified and verified professionals.
- Add patient-controlled sharing and revocation.

### Phase 5 — Consultation and payments
- Add consultation order lifecycle and appointment confirmation.
- Integrate a supported payment provider only after provider availability and compliance review.
- Verify payment callbacks/webhooks, use idempotency, maintain immutable transaction and commission ledgers, and implement refunds/disputes.
- Implement the agreed NeuroLens commission only after the percentage and commercial terms are explicitly finalized.
- Do not store card security codes or banking passwords.

### Phase 6 — Moderated community
- Launch only after moderation staffing, reporting/escalation procedures, privacy controls, and abuse handling are ready.
- Provide block/report tools and prohibit drug sourcing, sales, harassment, and harmful instructions.
- Keep public posts completely separate from private recovery records.

### Phase 7 — Crisis support
- Provide clear emergency guidance and local emergency-service information with a maintained source and review date.
- Never claim that automated detection reliably identifies every crisis.
- Do not make emergency escalation dependent on an AI response.
- Obtain qualified clinical and legal review before launch.

## Definition of done for each phase
- Code is integrated behind an explicit feature flag where appropriate.
- Automated tests cover authentication, authorization, user-data isolation, validation, and failure cases.
- No secrets or sensitive user data are written to logs.
- User-facing consent and privacy text is clear.
- Manual mobile-width review is completed.
- Deployment is separate from the main production branch until reviewed and explicitly approved.

## Current status (development branch only)
Implemented in code on `recovery-platform-development`:
- Recovery Space prototype: user-scoped self-reported check-ins, goals, weekly/monthly summaries, fictional story reflections, and a bounded rule-based support companion.
- Professional application intake and owner review states. Verification status is not itself a clinical licence check or patient-data permission.
- Patient Consent Centre: purpose-limited, revocable consent records for verified professionals, consent expiry processing, and patient-visible grant/revoke/expiry audit events.
- Secure Appointment Requests: a request can be created only when the patient has an active, unexpired `appointment_coordination` consent for that verified professional. Professional responses and reschedule decisions re-check verification and consent. Patients can request a new time, cancel with a reason, and verified professionals can mark an accepted appointment completed on or after its scheduled date. Free-text scheduling notes have been replaced by predefined scheduling-only messages; secure chat and medical-record sharing are not enabled.

Not implemented or not yet verified:
- Consent still does not grant access to recovery check-ins, journals, or other patient records.
- Consultation Fees & Billing prototype: verified professionals can publish a consultation fee in PKR; patients can generate an invoice for an accepted appointment; the ledger calculates a configurable 20–30% NeuroLens share (default 25%) and the professional remainder. Invoice status stays Awaiting payment.
- Account Plans & Fees prototype: supports configurable recovery-user and professional account fee request records, plus private sponsored-access requests for recovery users who cannot afford a fee. Owner Control Center now has database-backed account fee settings and a sponsorship request review queue. Sponsorship approval is only an administrative review outcome; it does not activate a paid plan or create payment credits.
- Payment Ledger prototype: includes provider-neutral signed-event verification primitives, idempotent event IDs, PKR amount matching, immutable-style transaction/ledger entries, paid/refunded statuses only after a valid HMAC-signed provider event, and user-owned refund review requests. A Payment History & Refunds page is integrated.
- Owner Control Center includes a refund review queue and ledger totals by entry type. Consultation payment events accrue separate platform-commission and professional-payable ledger entries; full refunds reverse both accounting entries.
- No live provider adapter, HTTP webhook endpoint, actual payment capture, automated refund processing, payouts, paid-plan activation, or recurring professional subscription billing is implemented. The event processor is not connected to a public endpoint and must not be treated as a live payment integration.
- Credential verification remains an owner-reviewed workflow requiring independent checks; it is not integrated with an authoritative licensing registry.
- Shared SQLite connection configuration now enables and verifies `PRAGMA foreign_keys = ON` for both the main app database factory and the legacy storage connection factory. Focused tests cover connection enforcement, cascade behavior, and rejection of orphaned inserts (`tests/test_sqlite_config.py`).
- Account deletion is still intentionally not implemented. A documented schema inventory now distinguishes the main app database (`neurolens_data.db`) from the legacy/social database (`NEUROLENS_DB`, default `neurolens.sqlite3`), whose separate `users` tables use different ID types. The inventory covers the main app's core tables, recovery/professional/consent/appointment/billing/payment tables, and the legacy storage tables. It identifies restrictive core foreign keys, missing owner foreign keys in selected audit/event tables, financial records currently configured to cascade with account/appointment deletion, and consent/payment evidence that needs a retention or de-identification policy. Uploaded media, backups, external provider records, deployment databases, and any uninspected modules still require inventory. A hard-delete action remains blocked pending full storage inventory, identity mapping, approved retention policy, staged cross-database deletion design, re-authentication, and end-to-end tests. See `docs/ACCOUNT_DELETION_POLICY.md`.
- Focused Python `unittest` coverage has been added for invalid payment signatures, amount mismatch, duplicate-event idempotency, commission split, and full-refund ledger reversal (`tests/test_payment_ledger.py`). Additional consent privacy tests cover patient-scoped listing, professional metadata-only visibility, cross-patient revocation denial, patient revocation/audit, and verified-professional eligibility (`tests/test_patient_consent.py`). Secure appointment authorization tests have now been added in `tests/test_secure_appointments.py` for active/purpose-specific/expiry/revocation consent checks, professional verification, patient/professional list scoping, cross-account cancellation/rescheduling denial, cancellation reason validation, and completion-date restrictions. Recovery Space privacy tests have now been added in `tests/test_recovery_space_privacy.py` for check-in and goal account isolation, owner-only update/delete, per-user weekly/monthly summaries, daily check-in upsert isolation, blank-user rejection, and SQLite account-deletion cascade behavior when foreign keys are enabled. The test fixtures explicitly enable SQLite foreign-key enforcement. The main app and legacy storage connection factories now enable SQLite foreign-key enforcement. This activates constraints already declared in their schemas; it does not add missing `ON DELETE CASCADE` clauses to legacy tables, repair historical orphan rows, or create an account-deletion workflow. The cascade tests demonstrate SQLite behavior for test schemas only. These test suites are committed but have not yet been executed in a project runtime; migration, provider-compatibility, reconciliation, broader security, and mobile UI tests remain pending. These test suites are committed but have not yet been executed in a project runtime; migration, provider-compatibility, reconciliation, broader security, and mobile UI tests remain pending.
- No changes have been merged to `main`, and nothing has been deployed from this development branch.

All items above describe code present on the development branch, not a production-ready or clinically validated service.
