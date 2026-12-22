"""Patient-issued, professional-bound invitations for Recovery Space sharing.

Invite tokens are random, stored only as SHA-256 hashes, expire quickly, and
can be redeemed once by the exact verified professional named in consent.
Subsequent reads require both a live share grant and current patient consent.
"""
from __future__ import annotations

import hashlib
import secrets
from datetime import date, datetime, timedelta, timezone
from typing import Any, Callable

import json
import streamlit as st

from modules.patient_consent import CONSENT_PURPOSES, list_patient_consents

ALLOWED_PURPOSES = frozenset({"recovery_summary", "recovery_goals"})
DEFAULT_INVITE_HOURS = 24


def _now(value: datetime | None = None) -> datetime:
    current = value or datetime.now(timezone.utc)
    if current.tzinfo is None:
        raise ValueError("A timezone-aware timestamp is required.")
    return current.astimezone(timezone.utc)


def _token_hash(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def init_recovery_share_tables(connection_factory: Callable[[], Any]) -> None:
    conn = connection_factory()
    try:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS recovery_share_invites (
                invite_id TEXT PRIMARY KEY,
                token_hash TEXT NOT NULL UNIQUE,
                consent_id TEXT NOT NULL,
                patient_user_id TEXT NOT NULL,
                professional_user_id TEXT NOT NULL,
                purpose TEXT NOT NULL,
                created_at TEXT NOT NULL,
                expires_at TEXT NOT NULL,
                redeemed_at TEXT,
                revoked_at TEXT
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS recovery_share_grants (
                grant_id TEXT PRIMARY KEY,
                invite_id TEXT NOT NULL UNIQUE,
                consent_id TEXT NOT NULL,
                patient_user_id TEXT NOT NULL,
                professional_user_id TEXT NOT NULL,
                purpose TEXT NOT NULL,
                created_at TEXT NOT NULL,
                expires_at TEXT NOT NULL,
                revoked_at TEXT
            )
        """)
        conn.execute("""
            CREATE INDEX IF NOT EXISTS idx_recovery_share_grants_professional
            ON recovery_share_grants(professional_user_id, purpose, expires_at)
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS recovery_share_audit (
                event_id TEXT PRIMARY KEY,
                event_type TEXT NOT NULL CHECK(event_type IN ('Created', 'Redeemed', 'Revoked')),
                invite_id TEXT NOT NULL,
                grant_id TEXT,
                patient_user_id TEXT NOT NULL,
                professional_user_id TEXT NOT NULL,
                purpose TEXT NOT NULL,
                occurred_at TEXT NOT NULL
            )
        """)
        conn.execute("""
            CREATE INDEX IF NOT EXISTS idx_recovery_share_audit_patient_time
            ON recovery_share_audit(patient_user_id, occurred_at DESC)
        """)
        conn.execute("""
            CREATE TRIGGER IF NOT EXISTS prevent_recovery_share_audit_update
            BEFORE UPDATE ON recovery_share_audit
            BEGIN
                SELECT RAISE(ABORT, 'Recovery share audit events are append-only');
            END
        """)
        conn.execute("""
            CREATE TRIGGER IF NOT EXISTS prevent_recovery_share_audit_delete
            BEFORE DELETE ON recovery_share_audit
            BEGIN
                SELECT RAISE(ABORT, 'Recovery share audit events are append-only');
            END
        """)
        conn.commit()
    finally:
        conn.close()


def _consent_is_active(
    conn: Any, consent_id: str, patient_id: str, professional_id: str,
    purpose: str, today: date,
) -> bool:
    row = conn.execute("""
        SELECT c.purposes_json
        FROM patient_professional_consents c
        JOIN users p ON p.id = c.patient_user_id
        JOIN users u ON u.id = c.professional_user_id
        JOIN professional_applications a ON a.user_id = c.professional_user_id
        WHERE c.consent_id = ? AND c.patient_user_id = ?
          AND c.professional_user_id = ? AND c.status = 'Active'
          AND c.expires_on >= ? AND p.active = 1 AND u.active = 1
          AND a.status = 'Verified'
    """, (consent_id, patient_id, professional_id, today.isoformat())).fetchone()
    if not row:
        return False
    import json
    try:
        purposes = json.loads(row["purposes_json"])
    except (TypeError, ValueError):
        return False
    return isinstance(purposes, list) and purpose in purposes


def create_recovery_share_invite(
    authenticated_patient_user_id: str,
    consent_id: str,
    purpose: str,
    connection_factory: Callable[[], Any],
    *,
    now: datetime | None = None,
    invite_hours: int = DEFAULT_INVITE_HOURS,
) -> str:
    """Create a one-use token; return the raw token once to the patient only."""
    if not authenticated_patient_user_id or not consent_id or purpose not in ALLOWED_PURPOSES:
        raise ValueError("A valid patient, consent and sharing purpose are required.")
    if isinstance(invite_hours, bool) or not isinstance(invite_hours, int) or not 1 <= invite_hours <= 24:
        raise ValueError("Invite duration must be between 1 and 24 hours.")
    current = _now(now)
    token = secrets.token_urlsafe(32)
    conn = connection_factory()
    try:
        conn.execute("BEGIN IMMEDIATE")
        row = conn.execute("""
            SELECT patient_user_id, professional_user_id
            FROM patient_professional_consents
            WHERE consent_id = ?
        """, (consent_id,)).fetchone()
        if not row or row["patient_user_id"] != authenticated_patient_user_id:
            raise ValueError("This consent does not belong to your account.")
        if not _consent_is_active(
            conn, consent_id, authenticated_patient_user_id,
            row["professional_user_id"], purpose, current.date(),
        ):
            raise ValueError("Active consent for this exact purpose is required.")
        invite_id = secrets.token_urlsafe(18)
        conn.execute("""
            INSERT INTO recovery_share_invites (
                invite_id, token_hash, consent_id, patient_user_id,
                professional_user_id, purpose, created_at, expires_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            invite_id, _token_hash(token), consent_id,
            authenticated_patient_user_id, row["professional_user_id"], purpose,
            current.isoformat(), (current + timedelta(hours=invite_hours)).isoformat(),
        ))
        conn.execute("""
            INSERT INTO recovery_share_audit
            (event_id, event_type, invite_id, patient_user_id, professional_user_id, purpose, occurred_at)
            VALUES (?, 'Created', ?, ?, ?, ?, ?)
        """, (secrets.token_urlsafe(18), invite_id, authenticated_patient_user_id,
              row["professional_user_id"], purpose, current.isoformat()))
        conn.commit()
        return token
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def redeem_recovery_share_invite(
    token: str,
    authenticated_professional_user_id: str,
    connection_factory: Callable[[], Any],
    *,
    now: datetime | None = None,
) -> str:
    """Redeem a one-use invite only from its specifically named professional."""
    if (
        not isinstance(token, str)
        or not token
        or len(token) > 256
        or not isinstance(authenticated_professional_user_id, str)
        or not authenticated_professional_user_id
    ):
        raise ValueError("A valid invite token and signed-in professional are required.")
    current = _now(now)
    conn = connection_factory()
    try:
        conn.execute("BEGIN IMMEDIATE")
        invite = conn.execute("""
            SELECT * FROM recovery_share_invites
            WHERE token_hash = ? AND professional_user_id = ?
              AND redeemed_at IS NULL AND revoked_at IS NULL
              AND expires_at > ?
        """, (_token_hash(token), authenticated_professional_user_id, current.isoformat())).fetchone()
        if not invite:
            raise ValueError("Invite is invalid, expired, already used, or not addressed to this account.")
        if not _consent_is_active(
            conn, invite["consent_id"], invite["patient_user_id"],
            authenticated_professional_user_id, invite["purpose"], current.date(),
        ):
            raise ValueError("The patient's consent is no longer active for this purpose.")
        grant_id = secrets.token_urlsafe(18)
        updated = conn.execute("""
            UPDATE recovery_share_invites SET redeemed_at = ?
            WHERE invite_id = ? AND redeemed_at IS NULL AND revoked_at IS NULL
        """, (current.isoformat(), invite["invite_id"]))
        if updated.rowcount != 1:
            raise ValueError("Invite has already been used.")
        conn.execute("""
            INSERT INTO recovery_share_grants (
                grant_id, invite_id, consent_id, patient_user_id,
                professional_user_id, purpose, created_at, expires_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            grant_id, invite["invite_id"], invite["consent_id"],
            invite["patient_user_id"], authenticated_professional_user_id,
            invite["purpose"], current.isoformat(), invite["expires_at"],
        ))
        conn.execute("""
            INSERT INTO recovery_share_audit
            (event_id, event_type, invite_id, grant_id, patient_user_id, professional_user_id, purpose, occurred_at)
            VALUES (?, 'Redeemed', ?, ?, ?, ?, ?, ?)
        """, (secrets.token_urlsafe(18), invite["invite_id"], grant_id,
              invite["patient_user_id"], authenticated_professional_user_id,
              invite["purpose"], current.isoformat()))
        conn.commit()
        return grant_id
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def list_professional_recovery_share_grants(
    authenticated_professional_user_id: str,
    purpose: str,
    connection_factory: Callable[[], Any],
    *,
    now: datetime | None = None,
) -> list[dict[str, Any]]:
    if not authenticated_professional_user_id or purpose not in ALLOWED_PURPOSES:
        return []
    current = _now(now)
    conn = connection_factory()
    try:
        rows = conn.execute("""
            SELECT g.grant_id, g.purpose, g.created_at, g.expires_at,
                   c.purposes_json
            FROM recovery_share_grants AS g
            JOIN patient_professional_consents AS c
              ON c.consent_id = g.consent_id
             AND c.patient_user_id = g.patient_user_id
             AND c.professional_user_id = g.professional_user_id
            JOIN users AS p ON p.id = g.patient_user_id
            JOIN users AS u ON u.id = g.professional_user_id
            JOIN professional_applications AS a ON a.user_id = g.professional_user_id
            WHERE g.professional_user_id = ? AND g.purpose = ?
              AND g.revoked_at IS NULL AND g.expires_at > ?
              AND c.status = 'Active' AND c.expires_on >= ?
              AND p.active = 1 AND u.active = 1 AND a.status = 'Verified'
            ORDER BY g.created_at DESC
        """, (
            authenticated_professional_user_id, purpose,
            current.isoformat(), current.date().isoformat(),
        )).fetchall()
        visible = []
        for row in rows:
            try:
                purposes = json.loads(row["purposes_json"])
            except (TypeError, ValueError):
                continue
            if isinstance(purposes, list) and purpose in purposes:
                item = dict(row)
                item.pop("purposes_json", None)
                visible.append(item)
        return visible
    finally:
        conn.close()


def list_patient_recovery_share_invites(
    authenticated_patient_user_id: str,
    connection_factory: Callable[[], Any],
    *,
    now: datetime | None = None,
) -> list[dict[str, Any]]:
    """List pending invitations belonging only to the signed-in patient."""
    if not authenticated_patient_user_id:
        return []
    current = _now(now)
    conn = connection_factory()
    try:
        rows = conn.execute("""
            SELECT i.invite_id, i.professional_user_id, i.purpose,
                   i.created_at, i.expires_at, c.purposes_json
            FROM recovery_share_invites AS i
            JOIN patient_professional_consents AS c
              ON c.consent_id = i.consent_id
             AND c.patient_user_id = i.patient_user_id
             AND c.professional_user_id = i.professional_user_id
            JOIN users AS p ON p.id = i.patient_user_id
            JOIN users AS u ON u.id = i.professional_user_id
            JOIN professional_applications AS a ON a.user_id = i.professional_user_id
            WHERE i.patient_user_id = ? AND i.redeemed_at IS NULL
              AND i.revoked_at IS NULL AND i.expires_at > ?
              AND c.status = 'Active' AND c.expires_on >= ?
              AND p.active = 1 AND u.active = 1 AND a.status = 'Verified'
            ORDER BY i.created_at DESC
        """, (
            authenticated_patient_user_id, current.isoformat(),
            current.date().isoformat(),
        )).fetchall()
        visible = []
        for row in rows:
            try:
                purposes = json.loads(row["purposes_json"])
            except (TypeError, ValueError):
                continue
            if isinstance(purposes, list) and row["purpose"] in purposes:
                item = dict(row)
                item.pop("purposes_json", None)
                visible.append(item)
        return visible
    finally:
        conn.close()


def revoke_recovery_share_invite(
    authenticated_patient_user_id: str,
    invite_id: str,
    connection_factory: Callable[[], Any],
    *,
    now: datetime | None = None,
) -> bool:
    """Cancel one pending invitation only when it belongs to the signed-in patient."""
    if not authenticated_patient_user_id or not invite_id:
        return False
    current = _now(now)
    conn = connection_factory()
    try:
        conn.execute("BEGIN IMMEDIATE")
        invite = conn.execute("""
            SELECT professional_user_id, purpose
            FROM recovery_share_invites
            WHERE invite_id = ? AND patient_user_id = ?
              AND redeemed_at IS NULL AND revoked_at IS NULL AND expires_at > ?
        """, (invite_id, authenticated_patient_user_id, current.isoformat())).fetchone()
        if not invite:
            conn.rollback()
            return False
        updated = conn.execute("""
            UPDATE recovery_share_invites SET revoked_at = ?
            WHERE invite_id = ? AND patient_user_id = ?
              AND redeemed_at IS NULL AND revoked_at IS NULL
        """, (current.isoformat(), invite_id, authenticated_patient_user_id))
        if updated.rowcount != 1:
            conn.rollback()
            return False
        conn.execute("""
            INSERT INTO recovery_share_audit
            (event_id, event_type, invite_id, grant_id, patient_user_id, professional_user_id, purpose, occurred_at)
            VALUES (?, 'Revoked', ?, NULL, ?, ?, ?, ?)
        """, (secrets.token_urlsafe(18), invite_id, authenticated_patient_user_id,
              invite["professional_user_id"], invite["purpose"], current.isoformat()))
        conn.commit()
        return True
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def list_patient_recovery_share_audit(
    authenticated_patient_user_id: str,
    connection_factory: Callable[[], Any],
    *,
    limit: int = 50,
) -> list[dict[str, Any]]:
    """Return a bounded, patient-scoped activity history without invite tokens."""
    if not authenticated_patient_user_id:
        return []
    if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 100:
        raise ValueError("Audit history limit must be between 1 and 100.")
    conn = connection_factory()
    try:
        rows = conn.execute("""
            SELECT event_type, purpose, occurred_at
            FROM recovery_share_audit
            WHERE patient_user_id = ?
            ORDER BY occurred_at DESC, event_id DESC
            LIMIT ?
        """, (authenticated_patient_user_id, limit)).fetchall()
        return [dict(row) for row in rows]
    finally:
        conn.close()


def list_patient_recovery_share_grants(
    authenticated_patient_user_id: str,
    connection_factory: Callable[[], Any],
    *,
    now: datetime | None = None,
) -> list[dict[str, Any]]:
    """List only the signed-in patient's active, unexpired individual shares."""
    if not authenticated_patient_user_id:
        return []
    current = _now(now)
    conn = connection_factory()
    try:
        rows = conn.execute("""
            SELECT g.grant_id, g.purpose, g.created_at, g.expires_at,
                   c.purposes_json
            FROM recovery_share_grants AS g
            JOIN patient_professional_consents AS c
              ON c.consent_id = g.consent_id
             AND c.patient_user_id = g.patient_user_id
             AND c.professional_user_id = g.professional_user_id
            JOIN users AS p ON p.id = g.patient_user_id
            JOIN users AS u ON u.id = g.professional_user_id
            JOIN professional_applications AS a ON a.user_id = g.professional_user_id
            WHERE g.patient_user_id = ? AND g.revoked_at IS NULL
              AND g.expires_at > ? AND c.status = 'Active'
              AND c.expires_on >= ? AND p.active = 1
              AND u.active = 1 AND a.status = 'Verified'
            ORDER BY g.created_at DESC
        """, (
            authenticated_patient_user_id, current.isoformat(),
            current.date().isoformat(),
        )).fetchall()
        visible = []
        for row in rows:
            try:
                purposes = json.loads(row["purposes_json"])
            except (TypeError, ValueError):
                continue
            if isinstance(purposes, list) and row["purpose"] in purposes:
                item = dict(row)
                item.pop("purposes_json", None)
                visible.append(item)
        return visible
    finally:
        conn.close()


def revoke_recovery_share_grant(
    authenticated_patient_user_id: str,
    grant_id: str,
    connection_factory: Callable[[], Any],
    *,
    now: datetime | None = None,
) -> bool:
    """Revoke one share only when it belongs to the authenticated patient."""
    if not authenticated_patient_user_id or not grant_id:
        return False
    current = _now(now)
    conn = connection_factory()
    try:
        conn.execute("BEGIN IMMEDIATE")
        grant = conn.execute("""
            SELECT invite_id, professional_user_id, purpose
            FROM recovery_share_grants
            WHERE grant_id = ? AND patient_user_id = ? AND revoked_at IS NULL
        """, (grant_id, authenticated_patient_user_id)).fetchone()
        if not grant:
            conn.rollback()
            return False
        updated = conn.execute("""
            UPDATE recovery_share_grants SET revoked_at = ?
            WHERE grant_id = ? AND patient_user_id = ? AND revoked_at IS NULL
        """, (current.isoformat(), grant_id, authenticated_patient_user_id))
        if updated.rowcount != 1:
            conn.rollback()
            return False
        conn.execute("""
            INSERT INTO recovery_share_audit
            (event_id, event_type, invite_id, grant_id, patient_user_id, professional_user_id, purpose, occurred_at)
            VALUES (?, 'Revoked', ?, ?, ?, ?, ?, ?)
        """, (secrets.token_urlsafe(18), grant["invite_id"], grant_id,
              authenticated_patient_user_id, grant["professional_user_id"],
              grant["purpose"], current.isoformat()))
        conn.commit()
        return True
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def get_granted_recovery_data(
    grant_id: str,
    authenticated_professional_user_id: str,
    purpose: str,
    connection_factory: Callable[[], Any],
    *,
    today: date | None = None,
    now: datetime | None = None,
) -> list[dict[str, Any]]:
    """Read data through an active grant and still-current exact patient consent."""
    if not grant_id or not authenticated_professional_user_id or purpose not in ALLOWED_PURPOSES:
        return []
    current = _now(now)
    conn = connection_factory()
    try:
        conn.execute("BEGIN")
        grant = conn.execute("""
            SELECT * FROM recovery_share_grants
            WHERE grant_id = ? AND professional_user_id = ?
              AND purpose = ? AND revoked_at IS NULL AND expires_at > ?
        """, (grant_id, authenticated_professional_user_id, purpose, current.isoformat())).fetchone()
        if not grant or not _consent_is_active(
            conn, grant["consent_id"], grant["patient_user_id"],
            authenticated_professional_user_id, purpose, today or current.date(),
        ):
            conn.rollback()
            return []
        if purpose == "recovery_summary":
            rows = conn.execute("""
                SELECT checkin_date, mood, energy, sleep_quality,
                       craving_level, support_preference
                FROM recovery_checkins WHERE user_id = ?
                ORDER BY checkin_date DESC LIMIT 30
            """, (grant["patient_user_id"],)).fetchall()
        else:
            rows = conn.execute("""
                SELECT goal_key, target_date, status, created_at, updated_at
                FROM recovery_goals WHERE user_id = ?
                ORDER BY CASE status WHEN 'Active' THEN 0 ELSE 1 END,
                         COALESCE(target_date, '9999-12-31') LIMIT 50
            """, (grant["patient_user_id"],)).fetchall()
        result = [dict(row) for row in rows]
        conn.commit()
        return result
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()



def render_patient_recovery_share_invites(user, connection_factory):
    patient_id = str(user.get("id", "")) if user else ""
    if not patient_id:
        return
    init_recovery_share_tables(connection_factory)
    st.subheader("Share selected Recovery Space information")
    st.caption("Create a one-use code for the verified professional already named in your consent. The code expires within 24 hours.")
    records = list_patient_consents(patient_id, connection_factory)
    choices = []
    for record in records:
        if record.get("status") != "Active" or record.get("expires_on", "") < date.today().isoformat():
            continue
        try:
            purposes = json.loads(record["purposes_json"])
        except (TypeError, ValueError):
            continue
        for purpose in purposes:
            if purpose in ALLOWED_PURPOSES:
                choices.append((record, purpose))
    if not choices:
        st.info("No active recovery-summary or recovery-goals consent is available to create a new share.")
    else:
        labels = {
            f"{item['full_name']} · {CONSENT_PURPOSES[purpose]} · expires {item['expires_on']}": (item, purpose)
            for item, purpose in choices
        }
        with st.form("create_recovery_share_invite"):
            selected = st.selectbox("Choose what to share and with whom", list(labels))
            confirm = st.checkbox("I understand this creates a one-use access code for the selected verified professional.")
            submitted = st.form_submit_button("Create secure sharing code")
        if submitted:
            if not confirm:
                st.error("Please confirm before creating a sharing code.")
            else:
                item, purpose = labels[selected]
                try:
                    token = create_recovery_share_invite(patient_id, item["consent_id"], purpose, connection_factory)
                    st.success("Your one-use code is ready. It is shown only in this session.")
                    st.code(token)
                    st.warning("Send this code only to the named professional using a channel you trust.")
                except ValueError as exc:
                    st.error(str(exc))
                except Exception:
                    st.error("A sharing code could not be created. Please try again.")

    st.markdown("**Your pending sharing codes**")
    pending_invites = list_patient_recovery_share_invites(patient_id, connection_factory)
    if not pending_invites:
        st.caption("You have no pending sharing codes.")
    else:
        for invite in pending_invites:
            left, right = st.columns([3, 1])
            left.caption(
                f"{CONSENT_PURPOSES.get(invite['purpose'], invite['purpose'])} · "
                f"expires {invite['expires_at'][:16]}"
            )
            if right.button("Cancel code", key=f"cancel_recovery_invite_{invite['invite_id']}"):
                try:
                    if revoke_recovery_share_invite(patient_id, invite["invite_id"], connection_factory):
                        st.success("The pending sharing code has been cancelled.")
                        st.rerun()
                    else:
                        st.info("This code is no longer pending.")
                except Exception:
                    st.error("The sharing code could not be cancelled. Please try again.")

    st.markdown("**Your active individual shares**")
    active_grants = list_patient_recovery_share_grants(patient_id, connection_factory)
    if not active_grants:
        st.caption("You have no active individual recovery shares.")
    else:
        for grant in active_grants:
            left, right = st.columns([3, 1])
            left.caption(
                f"{CONSENT_PURPOSES.get(grant['purpose'], grant['purpose'])} · "
                f"expires {grant['expires_at'][:16]}"
            )
            if right.button("Revoke share", key=f"revoke_recovery_share_{grant['grant_id']}"):
                try:
                    if revoke_recovery_share_grant(patient_id, grant["grant_id"], connection_factory):
                        st.success("This individual share has been revoked.")
                        st.rerun()
                    else:
                        st.info("This share is no longer active.")
                except Exception:
                    st.error("The share could not be revoked. Please try again.")

    with st.expander("Sharing activity history"):
        audit_events = list_patient_recovery_share_audit(patient_id, connection_factory)
        if not audit_events:
            st.caption("No sharing activity recorded yet.")
        else:
            st.dataframe([
                {
                    "Activity": event["event_type"],
                    "Information": CONSENT_PURPOSES.get(event["purpose"], event["purpose"]),
                    "Date (UTC)": event["occurred_at"][:19].replace("T", " "),
                }
                for event in audit_events
            ], use_container_width=True, hide_index=True)


def render_professional_recovery_sharing(user, connection_factory):
    professional_id = str(user.get("id", "")) if user else ""
    if not professional_id:
        return
    init_recovery_share_tables(connection_factory)
    st.subheader("Patient-authorized Recovery Space shares")
    st.caption("Only redeem a code a patient has intentionally sent to you. Codes are bound to your verified account, can be used once, and expire within 24 hours.")
    st.warning(
        "Access is checked again whenever records are loaded. If a patient revokes consent, "
        "stop viewing the information and refresh or close this page; information already "
        "rendered in an open browser cannot be remotely erased."
    )
    with st.form("redeem_recovery_share_invite"):
        token = st.text_input("One-use patient sharing code", type="password")
        submitted = st.form_submit_button("Redeem sharing code")
    if submitted:
        try:
            grant_id = redeem_recovery_share_invite(token.strip(), professional_id, connection_factory)
            st.success("Share activated. Patient identity is not displayed.")
            st.caption(f"Share reference: {grant_id[:10]}…")
            st.rerun()
        except ValueError as exc:
            st.error(str(exc))
        except Exception:
            st.error("The sharing code could not be redeemed. Please try again.")

    for purpose, heading in (("recovery_summary", "Recovery summaries"), ("recovery_goals", "Recovery goals")):
        st.markdown(f"**{heading}**")
        grants = list_professional_recovery_share_grants(professional_id, purpose, connection_factory)
        if not grants:
            st.caption("No active shares for this category.")
            continue
        options = {
            f"Share {grant['grant_id'][:10]}… · expires {grant['expires_at'][:16]}": grant["grant_id"]
            for grant in grants
        }
        selected = st.selectbox("Select a patient-authorized share", list(options), key=f"recovery_share_select_{purpose}")
        records = get_granted_recovery_data(options[selected], professional_id, purpose, connection_factory)
        if not records:
            st.info("No records are available. Consent may have expired or been revoked.")
        else:
            st.dataframe(records, use_container_width=True, hide_index=True)
            st.caption("Read-only, self-reported information; not a diagnosis or clinical assessment.")
