# NeuroLens International Payments Blueprint

Status: product and technical design only. No live payment provider is connected by this document.

## Goals
NeuroLens must support payments from international users as well as users in Pakistan. The system must separate customer checkout, platform fees, professional earnings, refunds, chargebacks, tax records, currency conversion, and payouts.

## Payment journeys
1. Patient/customer pays for an eligible consultation or paid service.
2. Professional pays a separately invoiced subscription, if applicable.
3. Research or community participation is never made conditional on payment.
4. Refunds, cancellations, disputes, and chargebacks are tracked against the original transaction.
5. Professional payouts are released only after provider settlement, risk checks, and any applicable hold period.

## Currency and checkout
- Store every monetary amount as integer minor units (e.g. cents/paisa) plus ISO 4217 currency code; never use floating-point arithmetic for money.
- Display the customer's charge currency, provider settlement currency, FX rate/source/time, conversion markup (if any), gateway fee, tax, platform fee, professional net, and refund terms before confirmation.
- Initial currency candidates: PKR, USD, GBP, EUR, AED, SAR, CAD; enable each only when the selected provider supports it for this merchant and transaction type.
- Use provider-hosted checkout or tokenization. Never store PAN, CVV, or raw card data in NeuroLens.
- Verify payment status with signed webhooks and server-to-server provider confirmation. Never trust a browser redirect alone.
- Use idempotency keys, immutable transaction references, webhook replay protection, and reconciliation reports.

## Pakistan merchant-provider evaluation (not a provider selection)
Potential acquiring partners to assess with direct merchant onboarding:
- UBL Internet Payment Gateway: its public FAQ says Pakistan-based registered businesses can apply and international Visa/Mastercard credit/debit cards are accepted. Confirm supported presentment currencies, settlement currency, subscription/recurring rules, refunds, and platform/marketplace payout support directly.
  - https://www.ubldigital.com/ublpay/InternetPaymentGateway
  - https://www.ubldigital.com/UBL-Digital/UBL-Netbanking/e-commerce-payment-gateway/FAQs
- Faysal Bank Internet Payment Gateway: its public page describes international cards, multiple currencies (including PKR, USD, GBP, EUR, CAD, SAR, SGD, AED), and PKR settlement. Confirm eligibility, merchant pricing, healthcare/service-category acceptance, recurring billing, and split settlement directly.
  - https://www.faysalbank.com/digital-solutions/internet-payment-gateway
- Bank Alfalah Internet Payment Gateway: its public page describes international schemes and PKR/USD support. Confirm merchant eligibility, supported international issuing countries, settlement, recurring payments, and marketplace capabilities.
  - https://www.bankalfalah.com/business-banking/retail-payment-solution/point-of-sale-internet-payment-gateway/

These are evaluation candidates only. Public feature pages do not prove that NeuroLens's business model, clinical-service category, platform commissions, or multi-party payouts will be approved.


## Current public-feature comparison (reviewed 2026-12-30)
This is a preliminary desk review of public product pages, not an underwriting decision or endorsement.

| Provider | Publicly described capabilities | Important limitations / questions |
|---|---|---|
| Faysal Bank IPG | International and local cards; customer-selected multi-currency acceptance including PKR, USD, GBP, EUR, CAD, SAR, SGD, AED; recurring transactions/tokenization; refunds; merchant portal and API. | FAQ says multi-currency customer charges are settled to the merchant in PKR. Requires a Faysal business account and valid NTN / Pakistan registration. Confirm NeuroLens category acceptance, fees, chargeback rules, and whether professional split payouts are supported. |
| UBL IPG | International Visa/Mastercard acceptance; API for PCI DSS-compliant merchants. | Public FAQ says multi-currency processing is not yet available and settlement is only to the merchant's UBL business account in PKR. Confirm recurring billing and marketplace payout capability. |
| Bank Alfalah IPG | International schemes; PKR and USD transaction support; recurring payments/tokenization; merchant portal and fraud controls. | Confirm merchant eligibility, exact currency/settlement flows, fees, clinical-services category acceptance, and third-party professional payouts. |

### Preliminary integration direction
- **First bank to approach for a detailed technical/merchant proposal: Faysal Bank**, because its public page currently describes the broadest multi-currency customer acceptance and recurring-payment feature set among this shortlist. This is a research-based shortlist, not a final selection.
- **Parallel alternative: Bank Alfalah**, especially if USD/PKR payment flows and recurring tokenization meet the business requirements.
- **UBL as another international-card option**, but its current public FAQ says no multi-currency processing and PKR-only merchant settlement.
- None of these public pages confirms marketplace split settlement to multiple independent professionals. Treat this as a separate mandatory approval question; do not build payout assumptions around ordinary gateway settlement.
- Payoneer is a possible eligible-business collection/receiving-account route for overseas business-client payments, not a substitute for website consumer card acquiring or a confirmed NeuroLens marketplace payout rail.

Public references reviewed:
- Faysal Bank: https://www.faysalbank.com/digital-solutions/internet-payment-gateway
- UBL: https://www.ubldigital.com/ublpay/InternetPaymentGateway and https://www.ubldigital.com/UBL-Digital/UBL-Netbanking/e-commerce-payment-gateway/FAQs
- Bank Alfalah: https://www.bankalfalah.com/business-banking/retail-payment-solution/point-of-sale-internet-payment-gateway/
- Payoneer Pakistan business guidance: https://www.payoneer.com/resources/country-guides/merchant-accounts-pakistan/

## International collections and payouts
- Distinguish a merchant acquiring gateway (customer card checkout) from a receiving account (business collections) and from a marketplace payout product (paying multiple independent professionals).
- Payoneer public material describes international business payment requests/receiving accounts for eligible Pakistani businesses; this is not proof that Payoneer Checkout or platform split payouts are available to NeuroLens. Obtain written eligibility and product confirmation.
  - https://www.payoneer.com/resources/country-guides/merchant-accounts-pakistan/
  - https://www.payoneer.com/receive-payments/
- Do not assume Stripe or PayPal merchant onboarding is available to a Pakistan-registered business. Any future foreign-entity route must be genuine, compliant, and provider-approved; never use borrowed or misrepresented business details.
- If no approved marketplace split-payout product is available, use a compliant merchant-of-record/marketplace arrangement or a carefully reviewed manual payout workflow. Do not represent ordinary bank transfers as automated split settlements.

## Ledger and fee rules
- Separate subscription invoices from consultation transactions.
- Calculate platform commission once on the clearly defined eligible base; do not double-deduct.
- Keep gateway/acquirer fees, FX costs, taxes, platform commission, professional gross, refunds, chargebacks, reserves, and payout amounts as distinct ledger entries.
- The earlier 50% subscription / 20% consultation figures are discussion examples only, not approved rates. Rates require provider cost modelling, professional agreements, tax/legal review, and clear disclosure.
- Never deduct fees from a patient's care access or make research consent a payment condition.

## Required records and controls
- PaymentIntent/order, provider transaction ID, payer and payee references, amount/currency, FX snapshot, fee breakdown, status history, webhook event IDs, refund/dispute references, payout batch ID, and reconciliation status.
- Role-based access; staff must not see full card credentials.
- Daily reconciliation; alerts for duplicate webhooks, unmatched settlements, chargebacks, failed payouts, and suspicious activity.
- Refund/cancellation policy, terms, privacy notice, tax invoices/receipts, and support/dispute route must be available before checkout.
- Country allow/deny rules, sanctions screening where legally required, fraud/risk controls, KYC/KYB, professional verification, and local licensing checks before enabling a market.
- Keep payment data separate from clinical records and research datasets.

## Launch gates
1. Confirm NeuroLens's legal entity, registration, tax status, and bank settlement account.
2. Obtain written provider confirmation for international cards, currency presentment, settlement, recurring subscriptions, refunds, healthcare/consultation category, and third-party professional payouts.
3. Confirm whether NeuroLens is merchant of record, marketplace, agent, or payment facilitator; do not choose this by code alone.
4. Complete legal, tax, privacy, consumer protection, and payment-provider review in each launch country.
5. Implement sandbox integration, webhook verification, ledger, refunds, disputes, payout reconciliation, and automated tests.
6. Launch only after live merchant approval and end-to-end test settlements.

## Important boundary
This blueprint does not create a live checkout, collect card details, initiate payouts, or certify compliance. Provider approval and the correct legal/payment structure are prerequisites.
