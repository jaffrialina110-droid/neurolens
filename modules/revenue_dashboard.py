"""Owner-only, illustrative revenue dashboard. No live payment operations."""
from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP


def split_amount_minor(gross_minor: int, platform_percent: int) -> dict:
    """Split integer minor currency units without floating-point rounding."""
    if type(gross_minor) is not int or gross_minor < 0:
        raise ValueError("gross_minor must be a non-negative integer")
    if type(platform_percent) is not int or not 0 <= platform_percent <= 100:
        raise ValueError("platform_percent must be an integer from 0 to 100")
    platform = int(
        (Decimal(gross_minor) * Decimal(platform_percent) / Decimal(100))
        .quantize(Decimal("1"), rounding=ROUND_HALF_UP)
    )
    return {"gross_minor": gross_minor, "platform_minor": platform,
            "professional_minor": gross_minor - platform}


def render_revenue_dashboard(st, pd):
    """Render demo-only financial operations view for the authenticated owner."""
    st.title("💳 Currency & Revenue Dashboard")
    st.caption("Owner preview · illustrative records only · no live payment or payout connection")
    st.warning(
        "Demo data only. Amounts, exchange rates and fee examples are fictional. "
        "Do not use this page as an accounting ledger or enter real patient/payment data."
    )

    records = [
        {"Reference": "NL-DEMO-001", "Type": "Consultation", "Currency": "PKR",
         "Gross minor": 500000, "Gateway fee minor": 12500, "FX fee minor": 0,
         "Tax minor": 0, "Platform fee minor": 100000, "Professional net minor": 387500,
         "Status": "Paid", "Refund": "None", "Payout": "Pending"},
        {"Reference": "NL-DEMO-002", "Type": "Consultation", "Currency": "USD",
         "Gross minor": 10000, "Gateway fee minor": 350, "FX fee minor": 100,
         "Tax minor": 0, "Platform fee minor": 2000, "Professional net minor": 7550,
         "Status": "Refunded", "Refund": "Full refund", "Payout": "Reconciled"},
        {"Reference": "NL-DEMO-003", "Type": "Professional subscription", "Currency": "GBP",
         "Gross minor": 1200, "Gateway fee minor": 45, "FX fee minor": 0,
         "Tax minor": 0, "Platform fee minor": 600, "Professional net minor": 555,
         "Status": "Paid", "Refund": "None", "Payout": "Pending"},
        {"Reference": "NL-DEMO-004", "Type": "Consultation", "Currency": "EUR",
         "Gross minor": 7500, "Gateway fee minor": 260, "FX fee minor": 75,
         "Tax minor": 0, "Platform fee minor": 1500, "Professional net minor": 5665,
         "Status": "Disputed", "Refund": "Under review", "Payout": "On hold"},
        {"Reference": "NL-DEMO-005", "Type": "Consultation", "Currency": "PKR",
         "Gross minor": 300000, "Gateway fee minor": 7500, "FX fee minor": 0,
         "Tax minor": 0, "Platform fee minor": 60000, "Professional net minor": 232500,
         "Status": "Failed", "Refund": "Payment reversal pending", "Payout": "Not eligible"},
    ]
    frame = pd.DataFrame(records)
    status_filter = st.multiselect(
        "Transaction status", ["Paid", "Refunded", "Disputed", "Failed"],
        default=["Paid", "Refunded", "Disputed", "Failed"],
        key="revenue_demo_status_filter",
    )
    filtered = frame[frame["Status"].isin(status_filter)].copy()
    st.subheader("Transaction overview")
    st.dataframe(filtered, use_container_width=True, hide_index=True)

    st.subheader("Currency totals (kept separate)")
    st.caption("Minor units are paisa/cents/pence. Different currencies are never added together.")
    for currency in ("PKR", "USD", "GBP", "EUR"):
        subset = filtered[filtered["Currency"] == currency]
        gross = int(subset["Gross minor"].sum())
        refunded = int(subset.loc[subset["Status"] == "Refunded", "Gross minor"].sum())
        if not subset.empty:
            divisor = 100
            st.metric(
                f"{currency} gross / visible records",
                f"{currency} {gross / divisor:,.2f}",
                help=f"Refunded gross in this filtered view: {currency} {refunded / divisor:,.2f}",
            )

    st.subheader("Refund and payout monitoring")
    c1, c2, c3 = st.columns(3)
    c1.metric("Refund requests / reversals", int(filtered["Refund"].ne("None").sum()))
    c2.metric("Payouts pending", int(filtered["Payout"].eq("Pending").sum()))
    c3.metric("Payouts on hold", int(filtered["Payout"].eq("On hold").sum()))
    st.info(
        "A refund becomes Completed only after the payment provider confirms it. "
        "A database status change alone is not proof of a refund. Disputed funds remain on hold "
        "until the provider's dispute process is resolved."
    )

    st.subheader("Illustrative fee breakdown")
    amount = st.number_input("Example gross amount (minor units)", min_value=0, value=10000, step=100,
                              key="revenue_demo_gross_minor")
    currency = st.selectbox("Example currency", ["USD", "PKR", "GBP", "EUR"],
                            key="revenue_demo_currency")
    gateway_percent = st.slider("Example gateway fee (%)", 0, 10, 3, key="revenue_demo_gateway_pct")
    platform_percent = st.slider("Draft platform share (%)", 0, 50, 20, key="revenue_demo_platform_pct")
    split = split_amount_minor(int(amount), int(platform_percent))
    gateway_fee = int((Decimal(amount) * Decimal(gateway_percent) / 100).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
    left, right = st.columns(2)
    left.metric("Platform share", f"{currency} {split['platform_minor'] / 100:,.2f}")
    right.metric("Professional share before other costs", f"{currency} {split['professional_minor'] / 100:,.2f}")
    st.caption(
        f"Example gateway fee: {currency} {gateway_fee / 100:,.2f}. "
        "Taxes, FX, refunds and chargebacks are separate ledger entries. "
        "The example does not calculate a real payout."
    )
    st.error(
        "No checkout, refund API, bank settlement, foreign-exchange feed or professional payout is connected. "
        "Live operation requires provider approval, verified webhooks, reconciliation and legal/tax review."
    )
