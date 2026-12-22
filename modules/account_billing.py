"""Account fee plans and non-payment checkout-intent prototype.

Prices are intentionally unconfigured until the owner sets policy values in
Streamlit secrets. This module never collects money or activates paid access.
"""
from __future__ import annotations
import secrets
from typing import Any
import streamlit as st


def _configured_price(secret_name):
    try:
        raw = st.secrets.get(secret_name)
    except Exception:
        raw = None
    if raw in (None, ""):
        return None
    try:
        value = int(raw)
    except (TypeError, ValueError):
        return None
    return value if 0 < value <= 1000000 else None


def init_account_billing(factory):
    conn = factory()
    try:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS platform_fee_settings (
                setting_key TEXT PRIMARY KEY,
                amount_pkr INTEGER NOT NULL,
                updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS account_fee_intents (
                intent_id TEXT PRIMARY KEY,
                user_id TEXT NOT NULL,
                account_type TEXT NOT NULL CHECK(account_type IN ('recovery_user', 'professional')),
                amount_pkr INTEGER NOT NULL,
                status TEXT NOT NULL DEFAULT 'Awaiting payment',
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS recovery_sponsorship_requests (
                request_id TEXT PRIMARY KEY,
                user_id TEXT NOT NULL,
                reason_category TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'Pending review',
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS sponsorship_review_audit (
                audit_id INTEGER PRIMARY KEY AUTOINCREMENT,
                request_id TEXT NOT NULL,
                actor_user_id TEXT NOT NULL,
                actor_email TEXT NOT NULL,
                previous_status TEXT NOT NULL,
                new_status TEXT NOT NULL,
                reviewed_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY(request_id) REFERENCES recovery_sponsorship_requests(request_id) ON DELETE CASCADE
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS account_fee_settings_audit (
                audit_id INTEGER PRIMARY KEY AUTOINCREMENT,
                setting_key TEXT NOT NULL,
                actor_user_id TEXT NOT NULL,
                actor_email TEXT NOT NULL,
                previous_amount_pkr INTEGER,
                new_amount_pkr INTEGER NOT NULL,
                reviewed_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
        """)
        conn.execute("CREATE INDEX IF NOT EXISTS idx_sponsorship_audit_request ON sponsorship_review_audit(request_id, reviewed_at)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_account_fee_intents_user ON account_fee_intents(user_id, created_at)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_sponsorship_user ON recovery_sponsorship_requests(user_id, created_at)")
        conn.commit()
    finally:
        conn.close()


def _configured_price_from_db(factory, account_type):
    key = "RECOVERY_ACCOUNT_FEE_PKR" if account_type == "recovery_user" else "PROFESSIONAL_ACCOUNT_FEE_PKR"
    conn = factory()
    try:
        row = conn.execute(
            "SELECT amount_pkr FROM platform_fee_settings WHERE setting_key = ?",
            (key,),
        ).fetchone()
        if row:
            value = int(row["amount_pkr"])
            return value if value > 0 else None
    finally:
        conn.close()
    secret = _configured_price(key)
    return secret


def _create_fee_intent(user_id, account_type, amount, factory):
    if account_type not in ("recovery_user", "professional"):
        raise ValueError("Invalid account category.")
    if isinstance(amount, bool):
        raise ValueError("Account fee must be a valid whole-PKR amount.")
    try:
        fee = int(amount)
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError("Account fee must be a valid whole-PKR amount.") from exc
    if isinstance(amount, str) and amount.strip() != str(fee):
        raise ValueError("Account fee must be a canonical whole-PKR amount.")
    try:
        if amount != fee:
            raise ValueError("Account fee must be a whole-PKR amount.")
    except TypeError as exc:
        raise ValueError("Account fee must be a valid whole-PKR amount.") from exc
    if fee <= 0 or fee > 1000000:
        raise ValueError("Account fee must be between PKR 1 and PKR 1,000,000.")
    conn = factory()
    try:
        conn.execute("BEGIN IMMEDIATE")
        active_user = conn.execute(
            "SELECT 1 FROM users WHERE id = ? AND active = 1",
            (user_id,),
        ).fetchone()
        if not active_user:
            raise ValueError("An active account is required to request an account fee.")
        if account_type == "professional":
            application = conn.execute(
                "SELECT 1 FROM professional_applications WHERE user_id = ? LIMIT 1",
                (user_id,),
            ).fetchone()
            if not application:
                raise ValueError("Submit your professional application before requesting its account fee invoice.")
        existing = conn.execute("""
            SELECT intent_id FROM account_fee_intents
            WHERE user_id = ? AND account_type = ? AND status = 'Awaiting payment'
            ORDER BY created_at DESC LIMIT 1
        """, (user_id, account_type)).fetchone()
        if existing:
            return existing["intent_id"]
        intent_id = secrets.token_urlsafe(18)
        conn.execute("""
            INSERT INTO account_fee_intents(intent_id, user_id, account_type, amount_pkr)
            VALUES (?, ?, ?, ?)
        """, (intent_id, user_id, account_type, fee))
        conn.commit()
        return intent_id
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def _request_sponsorship(user_id, reason, factory):
    allowed = {
        "I cannot afford the account fee right now",
        "I need temporary financial support",
        "I prefer not to share financial details",
    }
    if reason not in allowed:
        raise ValueError("Choose one of the available options.")
    conn = factory()
    try:
        conn.execute("BEGIN IMMEDIATE")
        active_user = conn.execute(
            "SELECT 1 FROM users WHERE id = ? AND active = 1",
            (user_id,),
        ).fetchone()
        if not active_user:
            raise ValueError("An active account is required to request sponsorship.")
        existing = conn.execute("""
            SELECT request_id FROM recovery_sponsorship_requests
            WHERE user_id = ? AND status = 'Pending review'
            LIMIT 1
        """, (user_id,)).fetchone()
        if existing:
            return existing["request_id"]
        request_id = secrets.token_urlsafe(18)
        conn.execute("""
            INSERT INTO recovery_sponsorship_requests(request_id, user_id, reason_category)
            VALUES (?, ?, ?)
        """, (request_id, user_id, reason))
        conn.commit()
        return request_id
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def render_account_billing(user, factory):
    user_id = str(user.get("id", "")) if user else ""
    if not user_id:
        st.info("Please sign in to view account fee options.")
        return
    init_account_billing(factory)
    recovery_fee = _configured_price_from_db(factory, "recovery_user")
    professional_fee = _configured_price_from_db(factory, "professional")

    st.title("Account Plans & Fees")
    st.warning(
        "Planning prototype only. No payment gateway is connected. "
        "Creating an invoice request does not charge you or activate a paid plan."
    )
    st.subheader("Recovery support account")
    if recovery_fee is None:
        st.info("Recovery account fee: Not configured yet.")
    else:
        st.write(f"Proposed account fee: PKR {recovery_fee:,}")
        if st.button("Create recovery account fee request", key="recovery_fee_intent"):
            try:
                intent = _create_fee_intent(user_id, "recovery_user", recovery_fee, factory)
                st.success("Fee request recorded: " + intent)
            except ValueError as exc:
                st.error(str(exc))

    st.markdown("**Financial access support**")
    st.caption("People seeking recovery support should not be excluded solely because they cannot afford a fee. Sponsorship requests are private and reviewed separately.")
    reason = st.selectbox(
        "If the fee is difficult to afford, choose an option",
        [
            "I cannot afford the account fee right now",
            "I need temporary financial support",
            "I prefer not to share financial details",
        ],
        key="recovery_sponsorship_reason",
    )
    if st.button("Request sponsored access review", key="request_recovery_sponsorship"):
        try:
            request_id = _request_sponsorship(user_id, reason, factory)
            st.success("Private sponsorship request recorded: " + request_id)
        except ValueError as exc:
            st.error(str(exc))

    st.divider()
    st.subheader("Professional account")
    if professional_fee is None:
        st.info("Professional account fee: Not configured yet.")
    else:
        st.write(f"Proposed account fee: PKR {professional_fee:,}")
        if st.button("Create professional account fee request", key="professional_fee_intent"):
            try:
                intent = _create_fee_intent(user_id, "professional", professional_fee, factory)
                st.success("Fee request recorded: " + intent)
            except ValueError as exc:
                st.error(str(exc))

    st.subheader("Your fee requests")
    conn = factory()
    try:
        rows = conn.execute("""
            SELECT account_type, amount_pkr, status, created_at
            FROM account_fee_intents WHERE user_id = ?
            ORDER BY created_at DESC LIMIT 20
        """, (user_id,)).fetchall()
        sponsorships = conn.execute("""
            SELECT reason_category, status, created_at
            FROM recovery_sponsorship_requests WHERE user_id = ?
            ORDER BY created_at DESC LIMIT 10
        """, (user_id,)).fetchall()
    finally:
        conn.close()
    for row in rows:
        st.write(
            f"{row['account_type'].replace('_', ' ').title()} · "
            f"PKR {int(row['amount_pkr']):,} · {row['status']}"
        )
    for row in sponsorships:
        st.write(f"Sponsored access · {row['status']} · {row['reason_category']}")
    if not rows and not sponsorships:
        st.caption("No account fee or sponsorship requests yet.")



def _require_account_billing_owner(user, owner_email):
    expected = str(owner_email or "").strip().lower()
    actual = str(user.get("email", "") or "").strip().lower() if isinstance(user, dict) else ""
    if not expected or not actual or actual != expected:
        raise PermissionError("Owner authorization is required.")


def _owner_set_account_fee(account_type, amount_pkr, factory, user, owner_email):
    _require_account_billing_owner(user, owner_email)
    actor_user_id = str(user.get("id", "") or "").strip() if isinstance(user, dict) else ""
    actor_email = str(user.get("email", "") or "").strip().lower() if isinstance(user, dict) else ""
    if not actor_user_id:
        raise PermissionError("A verified owner account ID is required.")
    if account_type not in ("recovery_user", "professional"):
        raise ValueError("Invalid account category.")
    if isinstance(amount_pkr, bool):
        raise ValueError("Fee must be a valid whole-PKR amount.")
    try:
        amount = int(amount_pkr)
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError("Fee must be a valid whole-PKR amount.") from exc
    if isinstance(amount_pkr, str) and amount_pkr.strip() != str(amount):
        raise ValueError("Fee must be a canonical whole-PKR amount.")
    if amount_pkr != amount:
        raise ValueError("Fee must be a whole-PKR amount.")
    if amount < 0 or amount > 1000000:
        raise ValueError("Fee must be between PKR 0 and PKR 1,000,000.")
    key = "RECOVERY_ACCOUNT_FEE_PKR" if account_type == "recovery_user" else "PROFESSIONAL_ACCOUNT_FEE_PKR"
    conn = factory()
    try:
        conn.execute("BEGIN IMMEDIATE")
        previous = conn.execute(
            "SELECT amount_pkr FROM platform_fee_settings WHERE setting_key = ?",
            (key,),
        ).fetchone()
        previous_amount = int(previous["amount_pkr"]) if previous else None
        conn.execute("""
            INSERT INTO platform_fee_settings(setting_key, amount_pkr, updated_at)
            VALUES (?, ?, CURRENT_TIMESTAMP)
            ON CONFLICT(setting_key) DO UPDATE SET
                amount_pkr = excluded.amount_pkr,
                updated_at = CURRENT_TIMESTAMP
        """, (key, amount))
        conn.execute("""
            INSERT INTO account_fee_settings_audit(
                setting_key, actor_user_id, actor_email,
                previous_amount_pkr, new_amount_pkr
            ) VALUES (?, ?, ?, ?, ?)
        """, (key, actor_user_id, actor_email, previous_amount, amount))
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()



def _owner_set_account_fees(recovery_amount_pkr, professional_amount_pkr, factory, user, owner_email):
    """Save both owner-configured account fees and audit rows atomically."""
    _require_account_billing_owner(user, owner_email)
    actor_user_id = str(user.get("id", "") or "").strip() if isinstance(user, dict) else ""
    actor_email = str(user.get("email", "") or "").strip().lower() if isinstance(user, dict) else ""
    if not actor_user_id:
        raise PermissionError("A verified owner account ID is required.")

    values = (
        ("RECOVERY_ACCOUNT_FEE_PKR", recovery_amount_pkr),
        ("PROFESSIONAL_ACCOUNT_FEE_PKR", professional_amount_pkr),
    )
    validated = []
    for key, raw in values:
        if isinstance(raw, bool):
            raise ValueError("Fee must be a valid whole-PKR amount.")
        try:
            amount = int(raw)
        except (TypeError, ValueError, OverflowError) as exc:
            raise ValueError("Fee must be a valid whole-PKR amount.") from exc
        if isinstance(raw, str) and raw.strip() != str(amount):
            raise ValueError("Fee must be a canonical whole-PKR amount.")
        if raw != amount or amount < 0 or amount > 1000000:
            raise ValueError("Fee must be a whole-PKR amount between PKR 0 and PKR 1,000,000.")
        validated.append((key, amount))

    conn = factory()
    try:
        conn.execute("BEGIN IMMEDIATE")
        for key, amount in validated:
            previous = conn.execute(
                "SELECT amount_pkr FROM platform_fee_settings WHERE setting_key = ?",
                (key,),
            ).fetchone()
            previous_amount = int(previous["amount_pkr"]) if previous else None
            conn.execute("""
                INSERT INTO platform_fee_settings(setting_key, amount_pkr, updated_at)
                VALUES (?, ?, CURRENT_TIMESTAMP)
                ON CONFLICT(setting_key) DO UPDATE SET
                    amount_pkr = excluded.amount_pkr,
                    updated_at = CURRENT_TIMESTAMP
            """, (key, amount))
            conn.execute("""
                INSERT INTO account_fee_settings_audit(
                    setting_key, actor_user_id, actor_email,
                    previous_amount_pkr, new_amount_pkr
                ) VALUES (?, ?, ?, ?, ?)
            """, (key, actor_user_id, actor_email, previous_amount, amount))
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def _owner_review_sponsorship(request_id, decision, factory, user, owner_email):
    _require_account_billing_owner(user, owner_email)
    actor_user_id = str(user.get("id", "") or "").strip() if isinstance(user, dict) else ""
    actor_email = str(user.get("email", "") or "").strip().lower() if isinstance(user, dict) else ""
    if not actor_user_id:
        raise PermissionError("A verified owner account ID is required.")
    allowed = {"Approved for sponsored access review", "Declined"}
    if decision not in allowed:
        raise ValueError("Invalid sponsorship review outcome.")
    conn = factory()
    try:
        conn.execute("BEGIN IMMEDIATE")
        row = conn.execute(
            "SELECT status FROM recovery_sponsorship_requests WHERE request_id = ?",
            (request_id,),
        ).fetchone()
        if not row or row["status"] != "Pending review":
            conn.rollback()
            return False
        cur = conn.execute("""
            UPDATE recovery_sponsorship_requests
            SET status = ?
            WHERE request_id = ? AND status = 'Pending review'
        """, (decision, request_id))
        if cur.rowcount != 1:
            conn.rollback()
            return False
        conn.execute("""
            INSERT INTO sponsorship_review_audit
            (request_id, actor_user_id, actor_email, previous_status, new_status)
            VALUES (?, ?, ?, ?, ?)
        """, (
            request_id, actor_user_id, actor_email,
            row["status"], decision,
        ))
        conn.commit()
        return True
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def render_owner_account_billing(factory, user, owner_email):
    _require_account_billing_owner(user, owner_email)
    init_account_billing(factory)
    st.subheader("Account fee settings")
    st.caption("Owner-only controls. Setting a price does not collect payment or activate paid access.")
    current_recovery = _configured_price_from_db(factory, "recovery_user") or 0
    current_professional = _configured_price_from_db(factory, "professional") or 0
    with st.form("owner_account_fee_settings_form"):
        recovery_fee = st.number_input(
            "Recovery user account fee (PKR; 0 = no fee configured)",
            min_value=0, max_value=1000000, step=100,
            value=current_recovery,
        )
        professional_fee = st.number_input(
            "Professional account fee (PKR; 0 = no fee configured)",
            min_value=0, max_value=1000000, step=100,
            value=current_professional,
        )
        save_fees = st.form_submit_button("Save account fee settings")
    if save_fees:
        try:
            _owner_set_account_fees(recovery_fee, professional_fee, factory, user, owner_email)
            st.success("Account fee settings saved.")
            st.rerun()
        except Exception:
            st.error("Fee settings could not be saved.")

    st.divider()
    st.subheader("Sponsored access requests")
    conn = factory()
    try:
        requests = conn.execute("""
            SELECT r.request_id, r.reason_category, r.status, r.created_at,
                   u.display_name, u.email
            FROM recovery_sponsorship_requests r
            JOIN users u ON u.id = r.user_id
            ORDER BY CASE WHEN r.status = 'Pending review' THEN 0 ELSE 1 END,
                     r.created_at DESC
            LIMIT 100
        """).fetchall()
        fee_intents = conn.execute("""
            SELECT i.intent_id, i.account_type, i.amount_pkr, i.status, i.created_at,
                   u.display_name, u.email
            FROM account_fee_intents i
            JOIN users u ON u.id = i.user_id
            ORDER BY i.created_at DESC LIMIT 100
        """).fetchall()
    finally:
        conn.close()

    if not requests:
        st.info("No sponsored access requests.")
    for request in requests:
        with st.container(border=True):
            st.write("**" + str(request["display_name"]) + "** · " + str(request["email"]))
            st.write(str(request["reason_category"]))
            st.caption(str(request["created_at"]) + " · " + str(request["status"]))
            if request["status"] == "Pending review":
                left, right = st.columns(2)
                with left:
                    if st.button("Approve review", key="sponsor_approve_" + request["request_id"]):
                        try:
                            reviewed = _owner_review_sponsorship(request["request_id"], "Approved for sponsored access review", factory, user, owner_email)
                            if reviewed:
                                st.success("Sponsorship request approved for follow-up.")
                            else:
                                st.info("This sponsorship request was already reviewed or is no longer available.")
                            st.rerun()
                        except Exception:
                            st.error("Could not update request.")
                with right:
                    if st.button("Decline", key="sponsor_decline_" + request["request_id"]):
                        try:
                            reviewed = _owner_review_sponsorship(request["request_id"], "Declined", factory, user, owner_email)
                            if reviewed:
                                st.success("Request declined.")
                            else:
                                st.info("This sponsorship request was already reviewed or is no longer available.")
                            st.rerun()
                        except Exception:
                            st.error("Could not update request.")

    st.divider()
    st.subheader("Sponsorship review audit")
    audit_conn = factory()
    try:
        audit_rows = audit_conn.execute("""
            SELECT request_id, actor_email, previous_status, new_status, reviewed_at
            FROM sponsorship_review_audit
            ORDER BY reviewed_at DESC LIMIT 50
        """).fetchall()
    finally:
        audit_conn.close()
    if audit_rows:
        st.dataframe([dict(row) for row in audit_rows], use_container_width=True, hide_index=True)
    else:
        st.caption("No sponsorship review decisions recorded yet.")

    st.divider()
    st.subheader("Account fee settings audit")
    fee_audit_conn = factory()
    try:
        fee_audit_rows = fee_audit_conn.execute("""
            SELECT setting_key, actor_email, previous_amount_pkr,
                   new_amount_pkr, reviewed_at
            FROM account_fee_settings_audit
            ORDER BY reviewed_at DESC LIMIT 50
        """).fetchall()
    finally:
        fee_audit_conn.close()
    if fee_audit_rows:
        st.dataframe([dict(row) for row in fee_audit_rows], use_container_width=True, hide_index=True)
    else:
        st.caption("No account fee changes recorded yet.")

    st.divider()
    st.subheader("Account fee requests (read-only)")
    st.caption("Payment verification is not connected. Do not mark any request as paid from this screen.")
    if fee_intents:
        st.dataframe([dict(row) for row in fee_intents], use_container_width=True, hide_index=True)
    else:
        st.info("No account fee requests.")
