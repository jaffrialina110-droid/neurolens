"""Configurable country-level payout rules for NeuroLens.

The defaults are illustrative only. They are not legal, tax, banking or provider
eligibility determinations and must be replaced with reviewed partner settings.
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class CountryPayoutPolicy:
    country_code: str
    currency: str
    minimum_payout_minor: int
    payout_frequency: str
    provider_enabled: bool = False
    tax_review_required: bool = True


def evaluate_payout_eligibility(
    policy: CountryPayoutPolicy,
    amount_minor: int,
    *,
    identity_verified: bool,
    licence_verified: bool,
    provider_country_supported: bool,
    tax_review_complete: bool,
    sanctions_screen_clear: bool,
    dispute_hold: bool = False,
) -> dict:
    """Return a fail-closed eligibility decision without moving funds."""
    if type(amount_minor) is not int or amount_minor < 0:
        raise ValueError("amount_minor must be a non-negative integer")
    if not isinstance(policy, CountryPayoutPolicy):
        raise TypeError("policy must be a CountryPayoutPolicy")
    if len(policy.country_code) != 2 or not policy.country_code.isalpha():
        raise ValueError("country_code must be a two-letter ISO-style code")
    if len(policy.currency) != 3 or not policy.currency.isalpha():
        raise ValueError("currency must be a three-letter ISO-style code")
    if type(policy.minimum_payout_minor) is not int or policy.minimum_payout_minor < 0:
        raise ValueError("minimum payout must be non-negative integer minor units")

    checks = {
        "professional identity not verified": identity_verified is True,
        "professional licence not verified": licence_verified is True,
        "payout provider not enabled for this country": policy.provider_enabled is True,
        "provider country support not confirmed": provider_country_supported is True,
        "tax review incomplete": (not policy.tax_review_required) or tax_review_complete is True,
        "sanctions screening not cleared": sanctions_screen_clear is True,
        "transaction is under dispute hold": dispute_hold is False,
        "below minimum payout threshold": amount_minor >= policy.minimum_payout_minor,
    }
    blockers = [reason for reason, passed in checks.items() if not passed]
    return {
        "eligible": not blockers,
        "status": "eligible_for_review" if not blockers else "blocked_pending_checks",
        "country_code": policy.country_code.upper(),
        "currency": policy.currency.upper(),
        "amount_minor": amount_minor,
        "minimum_payout_minor": policy.minimum_payout_minor,
        "blockers": blockers,
        "transfer_initiated": False,
    }


def render_country_payout_rules(st):
    """Show owner-only illustrative country rule configuration."""
    st.title("🗺️ Country Payout Rules & Compliance")
    st.caption("Owner preview · policy configuration only · no payout execution")
    st.warning(
        "The figures and countries below are demonstration placeholders, not confirmed "
        "banking support, legal advice, tax guidance or permission to pay professionals."
    )

    examples = [
        {"Country": "Pakistan", "ISO": "PK", "Currency": "PKR",
         "Minimum (minor units)": 500000, "Frequency": "Monthly",
         "Provider status": "Not configured", "Tax review": "Required"},
        {"Country": "United Kingdom", "ISO": "GB", "Currency": "GBP",
         "Minimum (minor units)": 5000, "Frequency": "Monthly",
         "Provider status": "Not configured", "Tax review": "Required"},
        {"Country": "United States", "ISO": "US", "Currency": "USD",
         "Minimum (minor units)": 5000, "Frequency": "Monthly",
         "Provider status": "Not configured", "Tax review": "Required"},
        {"Country": "United Arab Emirates", "ISO": "AE", "Currency": "AED",
         "Minimum (minor units)": 10000, "Frequency": "Monthly",
         "Provider status": "Not configured", "Tax review": "Required"},
    ]
    st.subheader("Illustrative country policy matrix")
    st.dataframe(examples, use_container_width=True, hide_index=True)
    st.caption(
        "Minor units are currency subunits (for example, 100 paisa = PKR 1). "
        "Do not assume all currencies use two decimal places in production."
    )

    st.subheader("Eligibility gate")
    st.markdown(
        "- Identity and professional licence checks must be completed independently.\n"
        "- Provider must confirm both merchant collection and professional payout in that country.\n"
        "- Country-specific tax, reporting, consumer and healthcare rules require review.\n"
        "- Sanctions screening and transaction monitoring must be cleared.\n"
        "- Refunds, chargebacks, reserves and disputes can block a payout.\n"
        "- Minimum payout and frequency must match the signed provider contract.\n"
        "- A successful eligibility check only permits a reviewed payout workflow; it never sends money."
    )

    st.subheader("Configuration readiness")
    st.metric("Countries configured for live payout", "0")
    st.metric("Provider payout integrations", "0")
    st.error(
        "Fail-closed mode: no country is enabled for live payout until the provider contract, "
        "country rules, tax review, KYC/KYB and professional verification are implemented and approved."
    )
