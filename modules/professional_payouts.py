"""Demo-only professional payout planning for NeuroLens.

This module does not collect bank details or initiate transfers.
"""
from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP


def calculate_professional_payout(
    gross_minor: int,
    platform_percent: int,
    gateway_fee_minor: int = 0,
    fx_fee_minor: int = 0,
    tax_withheld_minor: int = 0,
    reserve_minor: int = 0,
    disputed: bool = False,
) -> dict:
    """Calculate a proposed payout in integer minor currency units."""
    values = (gross_minor, gateway_fee_minor, fx_fee_minor, tax_withheld_minor, reserve_minor)
    if any(type(value) is not int or value < 0 for value in values):
        raise ValueError("All monetary amounts must be non-negative integer minor units")
    if type(platform_percent) is not int or not 0 <= platform_percent <= 100:
        raise ValueError("platform_percent must be an integer from 0 to 100")

    platform_fee = int(
        (Decimal(gross_minor) * Decimal(platform_percent) / Decimal(100))
        .quantize(Decimal("1"), rounding=ROUND_HALF_UP)
    )
    deductions = platform_fee + gateway_fee_minor + fx_fee_minor + tax_withheld_minor + reserve_minor
    available = max(0, gross_minor - deductions)
    status = "On hold — dispute" if disputed else ("Eligible" if available > 0 else "No payable balance")
    return {
        "gross_minor": gross_minor,
        "platform_fee_minor": platform_fee,
        "gateway_fee_minor": gateway_fee_minor,
        "fx_fee_minor": fx_fee_minor,
        "tax_withheld_minor": tax_withheld_minor,
        "reserve_minor": reserve_minor,
        "professional_net_minor": available,
        "status": status,
    }


def render_professional_payout_dashboard(st, pd):
    """Render owner-only illustrative payout ledger; no real personal data."""
    st.title("🌍 Global Professional Payouts")
    st.caption("Owner preview · demo records only · no bank details or transfers")
    st.warning(
        "Illustrative data only. This is not a live payout ledger. No bank account, "
        "wallet, identity document or payment credential is collected here."
    )

    rows = [
        {"Payout ref": "NL-PAYOUT-DEMO-01", "Professional": "Demo Professional A",
         "Country": "Pakistan", "Currency": "PKR", "Gross minor": 500000,
         "Platform fee minor": 100000, "Gateway/FX minor": 12500,
         "Tax/reserve minor": 0, "Net minor": 387500, "Status": "Eligible"},
        {"Payout ref": "NL-PAYOUT-DEMO-02", "Professional": "Demo Professional B",
         "Country": "United Kingdom", "Currency": "GBP", "Gross minor": 12000,
         "Platform fee minor": 2400, "Gateway/FX minor": 420,
         "Tax/reserve minor": 180, "Net minor": 9000, "Status": "Scheduled"},
        {"Payout ref": "NL-PAYOUT-DEMO-03", "Professional": "Demo Professional C",
         "Country": "United States", "Currency": "USD", "Gross minor": 10000,
         "Platform fee minor": 2000, "Gateway/FX minor": 450,
         "Tax/reserve minor": 0, "Net minor": 7550, "Status": "On hold — dispute"},
        {"Payout ref": "NL-PAYOUT-DEMO-04", "Professional": "Demo Professional D",
         "Country": "United Arab Emirates", "Currency": "AED", "Gross minor": 25000,
         "Platform fee minor": 5000, "Gateway/FX minor": 750,
         "Tax/reserve minor": 0, "Net minor": 19250, "Status": "Paid"},
    ]
    frame = pd.DataFrame(rows)
    statuses = ["Eligible", "Scheduled", "On hold — dispute", "Paid"]
    selected = st.multiselect("Payout status", statuses, default=statuses, key="payout_demo_status")
    view = frame[frame["Status"].isin(selected)].copy()
    st.subheader("Payout ledger")
    st.dataframe(view, use_container_width=True, hide_index=True)
    st.caption("All amounts are integer minor units. Currency totals must remain separate.")

    st.subheader("Country and currency settlement overview")
    for currency in ("PKR", "USD", "GBP", "AED"):
        part = view[view["Currency"] == currency]
        if not part.empty:
            gross = int(part["Gross minor"].sum()) / 100
            net = int(part["Net minor"].sum()) / 100
            st.metric(f"{currency} gross / net", f"{currency} {gross:,.2f} / {net:,.2f}")

    st.subheader("Payout calculation sandbox")
    currency = st.selectbox("Currency", ["PKR", "USD", "GBP", "EUR", "AED", "SAR", "CAD"],
                            key="payout_calc_currency")
    gross = st.number_input("Gross amount (minor units)", min_value=0, value=10000, step=100,
                            key="payout_calc_gross")
    share = st.slider("Draft platform commission (%)", 0, 50, 20, key="payout_calc_share")
    gateway = st.number_input("Gateway fee (minor units)", min_value=0, value=300, step=10,
                              key="payout_calc_gateway")
    fx = st.number_input("FX fee (minor units)", min_value=0, value=100, step=10,
                         key="payout_calc_fx")
    tax = st.number_input("Tax withheld (minor units)", min_value=0, value=0, step=10,
                          key="payout_calc_tax")
    reserve = st.number_input("Temporary reserve (minor units)", min_value=0, value=0, step=10,
                              key="payout_calc_reserve")
    disputed = st.checkbox("Mark this transaction as disputed", key="payout_calc_disputed")
    result = calculate_professional_payout(
        int(gross), int(share), int(gateway), int(fx), int(tax), int(reserve), disputed
    )
    a, b = st.columns(2)
    a.metric("Platform commission", f"{currency} {result['platform_fee_minor'] / 100:,.2f}")
    b.metric("Professional net estimate", f"{currency} {result['professional_net_minor'] / 100:,.2f}")
    st.info(f"Payout state: {result['status']}")
    st.caption(
        "The net estimate is a planning calculation, not an instruction to transfer money. "
        "Actual tax, reserves, fees, settlement currency, minimum payout and provider rules "
        "must be confirmed for each country and payment partner."
    )

    st.subheader("Required controls before real payouts")
    st.markdown(
        "- Verified professional identity and applicable licence/registration.\n"
        "- Provider-supported country, currency and payout method.\n"
        "- Confirmed KYC/KYB, tax and sanctions checks where required.\n"
        "- Clear gross amount, every deduction, net amount and payout schedule.\n"
        "- Refund/chargeback reserves and dispute holds.\n"
        "- Signed provider webhooks, reconciliation and immutable audit trail.\n"
        "- No payout to unverified or substituted third-party accounts."
    )
    st.error(
        "No payout provider, bank transfer API, KYC provider, FX feed or settlement account is connected. "
        "Do not enter real professional or patient information into this preview."
    )
