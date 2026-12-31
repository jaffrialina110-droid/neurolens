# NeuroLens Country Payout Rules & Compliance Blueprint

**Status:** Staging design only. No country is approved for live payout.

## 1. Purpose

Define a fail-closed framework for determining whether a professional payout may proceed to a separately reviewed payout workflow. A positive eligibility result is not a transfer instruction and does not replace provider approval, local legal review, tax advice, or professional credential verification.

## 2. Country policy record

Each country configuration should contain:

- ISO 3166-1 alpha-2 country code.
- ISO 4217 settlement currency and supported minor-unit exponent.
- Approved payment collection provider and payout provider identifiers.
- Provider-confirmed collection and payout capabilities, separately.
- Minimum and maximum payout thresholds.
- Payout frequency, cut-off dates, settlement windows and expected delays.
- Required KYC/KYB and professional credential evidence.
- Tax withholding/reporting configuration approved by qualified advisers.
- Consumer protection, healthcare-service and professional licensing requirements.
- Refund, chargeback, dispute, reserve and negative-balance rules.
- Policy owner, approval evidence, effective date and review date.

No country should be marked enabled based only on the existence of an international card gateway.

## 3. Fail-closed eligibility gates

A payout remains blocked unless all applicable checks pass:

1. Professional identity verification is complete.
2. Required professional licence/registration is verified for the service and jurisdiction.
3. Provider confirms the recipient country and payout method are supported.
4. The configured settlement currency and minor-unit rules are valid.
5. Tax and reporting review is complete.
6. Required sanctions and risk screening are cleared.
7. The underlying transaction is settled and reconciled.
8. Refund, chargeback, reserve and dispute checks permit release.
9. The amount meets provider-approved minimum and maximum thresholds.
10. The payout schedule and recipient terms have been accepted.

A blocked payout must have a machine-readable reason and an audit record. Manual overrides require authorized approval, a reason, and an immutable audit entry; high-risk legal or sanctions blocks must not be overridden by ordinary staff.

## 4. Currency and ledger controls

- Store money as integer minor units with an ISO currency code and explicit exponent.
- Never add balances across currencies.
- Record gross transaction, platform fee, gateway fee, FX conversion, tax, reserve, refund, chargeback and professional net as separate ledger entries.
- Record FX source, quote timestamp, source amount, destination amount and applied rate.
- Reconcile provider settlement reports against internal ledger entries.
- Use idempotency keys and unique provider references to prevent duplicate payouts.
- Do not treat an eligibility calculation as a posted ledger transaction.

## 5. Privacy and security

- Keep clinical/patient records separate from payout and professional identity records.
- Store only minimum necessary KYC status and verification references in the application; avoid retaining identity-document images unless legally necessary and securely governed.
- Apply role-based access, least privilege, MFA for privileged accounts, audit logging and retention limits.
- Professionals should see their own payout statements; platform-wide financial views are owner-only.
- Never expose recovery status, patient information or research participation in payout records.

## 6. Provider onboarding checklist

Before enabling a country, obtain written confirmation of:
- Merchant eligibility and accepted business/service categories.
- International card collection and local payment methods.
- Marketplace or third-party professional payouts, including split settlement if required.
- Supported recipient countries, currencies and payout rails.
- Fees, FX margins, settlement timelines and payout minimums.
- Refunds, chargebacks, reserves and negative-balance recovery.
- KYC/KYB, tax reporting, data processing and complaint handling.
- Sandbox access, webhook signing, reconciliation exports and incident support.

## 7. Current staging implementation

The modules/country_payout_rules.py module provides a basic fail-closed eligibility function and an illustrative owner preview. It is not a production rules engine. Country examples and threshold values are placeholders and must not be interpreted as confirmed provider or legal availability.

The modules/professional_payouts.py module provides an illustrative payout calculation. Neither module sends money, verifies credentials, screens sanctions, or connects to a payment provider.

## 8. Release criteria

Live payouts remain disabled until country-specific legal and tax reviews, provider contracts, KYC/KYB, professional verification, security review, webhook verification, ledger reconciliation, refund/dispute handling, operational monitoring and end-to-end sandbox tests are complete and formally approved.
