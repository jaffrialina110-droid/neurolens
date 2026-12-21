"""Consent-gated appointment coordination. No recovery records are exposed."""
from __future__ import annotations
import secrets
import sqlite3
from datetime import date, datetime, timedelta
from typing import Any, Callable
import streamlit as st


def _db(factory: Callable[[], Any]):
    return factory()


def init_secure_appointments(factory):
    conn = _db(factory)
    try:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS secure_appointment_requests (
                request_id TEXT PRIMARY KEY,
                patient_user_id TEXT NOT NULL,
                professional_user_id TEXT NOT NULL,
                preferred_date TEXT NOT NULL,
                preferred_time TEXT NOT NULL,
                scheduling_note TEXT NOT NULL DEFAULT '',
                status TEXT NOT NULL DEFAULT 'Pending',
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY(patient_user_id) REFERENCES users(id) ON DELETE CASCADE,
                FOREIGN KEY(professional_user_id) REFERENCES users(id) ON DELETE CASCADE
            )
        """)
        conn.execute("CREATE INDEX IF NOT EXISTS idx_secure_appt_professional ON secure_appointment_requests(professional_user_id, status)")
        conn.execute("""
            CREATE TABLE IF NOT EXISTS professional_weekly_availability (
                availability_id INTEGER PRIMARY KEY AUTOINCREMENT,
                professional_user_id TEXT NOT NULL,
                weekday INTEGER NOT NULL CHECK(weekday BETWEEN 0 AND 6),
                start_time TEXT NOT NULL,
                end_time TEXT NOT NULL,
                active INTEGER NOT NULL DEFAULT 1 CHECK(active IN (0, 1)),
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(professional_user_id, weekday, start_time, end_time),
                FOREIGN KEY(professional_user_id) REFERENCES users(id) ON DELETE CASCADE
            )
        """)
        conn.execute("""
            CREATE INDEX IF NOT EXISTS idx_professional_availability_weekday
            ON professional_weekly_availability(professional_user_id, weekday, active)
        """)
        conn.execute("CREATE INDEX IF NOT EXISTS idx_secure_appt_patient ON secure_appointment_requests(patient_user_id, created_at)")
        conn.execute("""
            CREATE TABLE IF NOT EXISTS appointment_status_history (
                event_id INTEGER PRIMARY KEY AUTOINCREMENT,
                request_id TEXT NOT NULL,
                actor_user_id TEXT NOT NULL,
                event_type TEXT NOT NULL,
                previous_status TEXT NOT NULL DEFAULT '',
                new_status TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
        """)
        conn.execute("CREATE INDEX IF NOT EXISTS idx_appointment_history_request ON appointment_status_history(request_id, event_id DESC)")
        conn.execute("""
            CREATE TABLE IF NOT EXISTS appointment_notifications (
                notification_id INTEGER PRIMARY KEY AUTOINCREMENT,
                recipient_user_id TEXT NOT NULL,
                request_id TEXT NOT NULL,
                message TEXT NOT NULL,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                read_at TEXT
            )
        """)
        conn.execute("CREATE INDEX IF NOT EXISTS idx_appointment_notifications_recipient ON appointment_notifications(recipient_user_id, read_at, notification_id DESC)")

        existing = {row["name"] for row in conn.execute("PRAGMA table_info(secure_appointment_requests)").fetchall()}
        for column, definition in {
            "cancel_reason": "TEXT NOT NULL DEFAULT ''",
            "reschedule_date": "TEXT",
            "reschedule_time": "TEXT",
            "reschedule_status": "TEXT NOT NULL DEFAULT ''",
            "replacement_for_request_id": "TEXT",
        }.items():
            if column not in existing:
                conn.execute(f"ALTER TABLE secure_appointment_requests ADD COLUMN {column} {definition}")
        conn.execute(
            """
            CREATE UNIQUE INDEX IF NOT EXISTS idx_appointment_single_replacement
            ON secure_appointment_requests(replacement_for_request_id)
            WHERE replacement_for_request_id IS NOT NULL
            """
        )
        # Enforce one accepted exact-time booking per professional/date at the
        # database layer as well as in application checks, preventing concurrent
        # acceptance/reschedule operations from double-booking the same slot.
        conn.execute(
            """
            CREATE UNIQUE INDEX IF NOT EXISTS idx_appointment_unique_accepted_slot
            ON secure_appointment_requests(
                professional_user_id, preferred_date, preferred_time
            )
            WHERE status = 'Accepted'
              AND preferred_time GLOB '[0-2][0-9]:[0-5][0-9]'
            """
        )
        conn.commit()
    finally:
        conn.close()


def _active_scope(conn, patient_id, professional_id):
    return bool(conn.execute("""
        SELECT 1
        FROM patient_professional_consents c
        JOIN professional_applications a ON a.user_id = c.professional_user_id
        JOIN users u ON u.id = c.professional_user_id
        JOIN users patient ON patient.id = c.patient_user_id
        WHERE c.patient_user_id = ? AND c.professional_user_id = ?
          AND c.status = 'Active' AND c.expires_on >= ?
          AND a.status = 'Verified' AND u.active = 1
          AND patient.active = 1
          AND EXISTS (
              SELECT 1 FROM json_each(c.purposes_json)
              WHERE value = 'appointment_coordination'
          )
        LIMIT 1
    """, (patient_id, professional_id, date.today().isoformat())).fetchone())


def _verified_professional(conn, professional_id):
    return bool(conn.execute("""
        SELECT 1 FROM professional_applications a
        JOIN users u ON u.id = a.user_id
        WHERE a.user_id = ? AND a.status = 'Verified' AND u.active = 1
    """, (professional_id,)).fetchone())


def _record_appointment_event(
    conn, request_id, actor_user_id, event_type,
    previous_status="", new_status="", recipient_user_id=None, message=None
):
    conn.execute("""
        INSERT INTO appointment_status_history
        (request_id, actor_user_id, event_type, previous_status, new_status)
        VALUES (?, ?, ?, ?, ?)
    """, (request_id, actor_user_id, event_type, previous_status or "", new_status or ""))
    if recipient_user_id and message:
        conn.execute("""
            INSERT INTO appointment_notifications
            (recipient_user_id, request_id, message)
            VALUES (?, ?, ?)
        """, (recipient_user_id, request_id, message))


def list_appointment_notifications(user_id, factory, limit=30, status="all"):
    """List only this account's notifications, optionally filtered by read state."""
    if not user_id:
        return []
    if status not in {"all", "unread", "read"}:
        raise ValueError("Notification status must be all, unread, or read.")
    safe_limit = max(1, min(int(limit), 100))
    read_clause = ""
    if status == "unread":
        read_clause = " AND read_at IS NULL"
    elif status == "read":
        read_clause = " AND read_at IS NOT NULL"
    conn = _db(factory)
    try:
        rows = conn.execute(f"""
            SELECT notification_id, request_id, message, created_at, read_at
            FROM appointment_notifications
            WHERE recipient_user_id = ? {read_clause}
            ORDER BY notification_id DESC LIMIT ?
        """, (user_id, safe_limit)).fetchall()
        return [dict(row) for row in rows]
    finally:
        conn.close()


def count_unread_appointment_notifications(user_id, factory):
    """Count only unread appointment notifications belonging to this account."""
    if not user_id:
        return 0
    conn = _db(factory)
    try:
        row = conn.execute("""
            SELECT COUNT(*) AS total FROM appointment_notifications
            WHERE recipient_user_id = ? AND read_at IS NULL
        """, (user_id,)).fetchone()
        return int(row["total"])
    finally:
        conn.close()


def mark_all_appointment_notifications_read(user_id, factory):
    """Mark only this account's unread appointment notifications as read."""
    if not user_id:
        return 0
    conn = _db(factory)
    try:
        cur = conn.execute("""
            UPDATE appointment_notifications
            SET read_at = CURRENT_TIMESTAMP
            WHERE recipient_user_id = ? AND read_at IS NULL
        """, (user_id,))
        conn.commit()
        return cur.rowcount
    finally:
        conn.close()


def mark_appointment_notification_read(notification_id, user_id, factory):
    conn = _db(factory)
    try:
        cur = conn.execute("""
            UPDATE appointment_notifications
            SET read_at = CURRENT_TIMESTAMP
            WHERE notification_id = ? AND recipient_user_id = ? AND read_at IS NULL
        """, (int(notification_id), user_id))
        conn.commit()
        return cur.rowcount == 1
    finally:
        conn.close()


def list_appointment_history(request_id, viewer_user_id, factory):
    """Return scheduling history only to the patient or the assigned verified professional."""
    if not request_id or not viewer_user_id:
        return []
    conn = _db(factory)
    try:
        appointment = conn.execute("""
            SELECT patient_user_id, professional_user_id
            FROM secure_appointment_requests
            WHERE request_id = ?
        """, (request_id,)).fetchone()
        if not appointment:
            return []
        is_patient = appointment["patient_user_id"] == viewer_user_id
        is_professional = (
            appointment["professional_user_id"] == viewer_user_id
            and _verified_professional(conn, viewer_user_id)
            and _active_scope(
                conn, appointment["patient_user_id"], viewer_user_id
            )
        )
        if not (is_patient or is_professional):
            return []
        other_party_user_id = (
            appointment["professional_user_id"]
            if is_patient else appointment["patient_user_id"]
        )
        rows = conn.execute("""
            SELECT h.event_type, h.previous_status, h.new_status, h.created_at,
                   CASE
                       WHEN h.actor_user_id = ? THEN 'You'
                       WHEN h.actor_user_id = ? THEN 'Other party'
                       ELSE 'System'
                   END AS actor
            FROM appointment_status_history h
            WHERE h.request_id = ?
            ORDER BY h.event_id ASC
        """, (
            viewer_user_id, other_party_user_id, request_id,
        )).fetchall()
        return [dict(row) for row in rows]
    finally:
        conn.close()


WEEKDAY_LABELS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]


def _valid_clock(value):
    if not isinstance(value, str) or len(value) != 5 or value[2] != ":":
        return False
    try:
        hour, minute = (int(part) for part in value.split(":"))
    except (TypeError, ValueError):
        return False
    return 0 <= hour <= 23 and minute in {0, 30}


def available_slots_for_date(professional_id, appointment_date, factory, exclude_request_id=None):
    """Return half-hour starts inside the weekly schedule, excluding accepted bookings."""
    if appointment_date < date.today() or appointment_date > date.today() + timedelta(days=90):
        return []
    conn = _db(factory)
    try:
        if not _verified_professional(conn, professional_id):
            return []
        windows = conn.execute("""
            SELECT start_time, end_time FROM professional_weekly_availability
            WHERE professional_user_id = ? AND weekday = ? AND active = 1
            ORDER BY start_time
        """, (professional_id, appointment_date.weekday())).fetchall()
        booked = conn.execute("""
            SELECT preferred_time FROM secure_appointment_requests
            WHERE professional_user_id = ? AND preferred_date = ?
              AND status = 'Accepted'
              AND (? IS NULL OR request_id != ?)
        """, (professional_id, appointment_date.isoformat(),
              exclude_request_id, exclude_request_id)).fetchall()
        occupied = {row["preferred_time"] for row in booked}
        slots = []
        for window in windows:
            current = datetime.strptime(window["start_time"], "%H:%M")
            end = datetime.strptime(window["end_time"], "%H:%M")
            while current + timedelta(minutes=30) <= end:
                value = current.strftime("%H:%M")
                if value not in occupied:
                    slots.append(value)
                current += timedelta(minutes=30)
        return slots
    finally:
        conn.close()


def save_professional_availability(professional_id, weekday, start_time, end_time, factory):
    """Add a recurring weekly availability window for a verified active professional."""
    try:
        weekday = int(weekday)
    except (TypeError, ValueError):
        raise ValueError("Choose a valid weekday.")
    if weekday < 0 or weekday > 6:
        raise ValueError("Choose a valid weekday.")
    if not _valid_clock(start_time) or not _valid_clock(end_time):
        raise ValueError("Choose valid half-hour times.")
    if start_time >= end_time:
        raise ValueError("End time must be later than start time.")
    conn = _db(factory)
    try:
        if not _verified_professional(conn, professional_id):
            raise ValueError("Only verified, active professionals can manage availability.")
        overlaps = conn.execute("""
            SELECT 1 FROM professional_weekly_availability
            WHERE professional_user_id = ? AND weekday = ? AND active = 1
              AND start_time < ? AND end_time > ?
            LIMIT 1
        """, (professional_id, weekday, end_time, start_time)).fetchone()
        if overlaps:
            raise ValueError("This time overlaps an existing availability window.")
        conn.execute("""
            INSERT INTO professional_weekly_availability
            (professional_user_id, weekday, start_time, end_time)
            VALUES (?, ?, ?, ?)
        """, (professional_id, weekday, start_time, end_time))
        conn.commit()
        return True
    except sqlite3.IntegrityError as exc:
        conn.rollback()
        raise ValueError("This availability window already exists.") from exc
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def list_professional_availability(professional_id, factory, patient_id=None):
    """Patients may view a schedule only while their appointment consent is active."""
    conn = _db(factory)
    try:
        if patient_id is not None and not _active_scope(conn, patient_id, professional_id):
            return []
        if not _verified_professional(conn, professional_id):
            return []
        rows = conn.execute("""
            SELECT availability_id, weekday, start_time, end_time
            FROM professional_weekly_availability
            WHERE professional_user_id = ? AND active = 1
            ORDER BY weekday, start_time
        """, (professional_id,)).fetchall()
        return [dict(row) for row in rows]
    finally:
        conn.close()


def delete_professional_availability(availability_id, professional_id, factory):
    conn = _db(factory)
    try:
        if not _verified_professional(conn, professional_id):
            raise ValueError("Only verified, active professionals can manage availability.")
        cur = conn.execute("""
            DELETE FROM professional_weekly_availability
            WHERE availability_id = ? AND professional_user_id = ?
        """, (int(availability_id), professional_id))
        conn.commit()
        return cur.rowcount == 1
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def eligible_professionals(patient_id, factory):
    conn = _db(factory)
    try:
        rows = conn.execute("""
            SELECT DISTINCT u.id AS professional_id, a.full_name, a.professional_type
            FROM patient_professional_consents c
            JOIN professional_applications a ON a.user_id = c.professional_user_id
            JOIN users u ON u.id = c.professional_user_id
            WHERE c.patient_user_id = ? AND c.status = 'Active'
              AND c.expires_on >= ? AND a.status = 'Verified' AND u.active = 1
              AND EXISTS (
                  SELECT 1 FROM json_each(c.purposes_json)
                  WHERE value = 'appointment_coordination'
              )
            ORDER BY a.full_name COLLATE NOCASE
        """, (patient_id, date.today().isoformat())).fetchall()
        return [dict(row) for row in rows]
    finally:
        conn.close()


ALLOWED_SCHEDULING_NOTES = {
    "No additional note",
    "Please contact me about available times",
    "I may need to adjust the proposed time",
    "Please suggest another time",
}


def create_request(patient_id, professional_id, preferred_date, preferred_time, note, factory):
    if not patient_id or not professional_id or patient_id == professional_id:
        raise ValueError("Choose a valid professional.")
    if preferred_date < date.today() or preferred_date > date.today() + timedelta(days=90):
        raise ValueError("Choose a date within the next 90 days.")
    exact_time = _valid_clock(preferred_time)
    if preferred_time not in {"Flexible", "Morning", "Afternoon", "Evening"} and not exact_time:
        raise ValueError("Choose a valid time preference.")
    note = (note or "").strip()
    if note not in ALLOWED_SCHEDULING_NOTES:
        raise ValueError("Choose one of the approved scheduling-only messages.")
    conn = _db(factory)
    request_id = secrets.token_urlsafe(18)
    try:
        if not _active_scope(conn, patient_id, professional_id):
            raise ValueError("Active appointment-coordination consent is required.")
        if exact_time:
            inside = conn.execute("""
                SELECT 1 FROM professional_weekly_availability
                WHERE professional_user_id = ? AND weekday = ? AND active = 1
                  AND start_time <= ? AND end_time > ?
                LIMIT 1
            """, (professional_id, preferred_date.weekday(), preferred_time, preferred_time)).fetchone()
            if not inside:
                raise ValueError("Choose a time inside the professional's published availability.")
            occupied = conn.execute("""
                SELECT 1 FROM secure_appointment_requests
                WHERE professional_user_id = ? AND preferred_date = ?
                  AND preferred_time = ? AND status = 'Accepted'
                LIMIT 1
            """, (professional_id, preferred_date.isoformat(), preferred_time)).fetchone()
            if occupied:
                raise ValueError("That appointment time has already been booked.")
        conn.execute("""
            INSERT INTO secure_appointment_requests
            (request_id, patient_user_id, professional_user_id, preferred_date, preferred_time, scheduling_note)
            VALUES (?, ?, ?, ?, ?, ?)
        """, (request_id, patient_id, professional_id, preferred_date.isoformat(), preferred_time, note))
        _record_appointment_event(
            conn, request_id, patient_id, "Request created", "", "Pending",
            professional_id, "A patient sent you a new appointment request."
        )
        conn.commit()
        return request_id
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def create_replacement_request(
    patient_id, original_request_id, new_professional_id,
    preferred_date, preferred_time, note, factory
):
    """Create a patient-authorized replacement; never transfers consent or data."""
    if not patient_id or not original_request_id or not new_professional_id:
        raise ValueError("Choose a valid replacement appointment.")
    if preferred_date < date.today() or preferred_date > date.today() + timedelta(days=90):
        raise ValueError("Choose a date within the next 90 days.")
    if preferred_time not in {"Flexible", "Morning", "Afternoon", "Evening"}:
        raise ValueError("Choose a valid time preference.")
    note = (note or "").strip()
    if note not in ALLOWED_SCHEDULING_NOTES:
        raise ValueError("Choose one of the approved scheduling-only messages.")

    conn = _db(factory)
    replacement_id = secrets.token_urlsafe(18)
    try:
        original = conn.execute(
            """
            SELECT professional_user_id, status
            FROM secure_appointment_requests
            WHERE request_id = ? AND patient_user_id = ?
            """,
            (original_request_id, patient_id),
        ).fetchone()
        if not original or original["status"] != "Professional unavailable":
            raise ValueError("Only your unavailable appointment can be replaced.")
        if original["professional_user_id"] == new_professional_id:
            raise ValueError("Choose a different verified professional.")
        if not _active_scope(conn, patient_id, new_professional_id):
            raise ValueError(
                "Active appointment-coordination consent with the new professional is required. "
                "Grant consent separately before requesting a replacement."
            )
        conn.execute(
            """
            INSERT INTO secure_appointment_requests (
                request_id, patient_user_id, professional_user_id,
                preferred_date, preferred_time, scheduling_note,
                replacement_for_request_id
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                replacement_id, patient_id, new_professional_id,
                preferred_date.isoformat(), preferred_time, note,
                original_request_id,
            ),
        )
        _record_appointment_event(
            conn, replacement_id, patient_id, "Replacement request created", "", "Pending",
            new_professional_id, "A patient sent you a replacement appointment request."
        )
        conn.commit()
        return replacement_id
    except sqlite3.IntegrityError as exc:
        conn.rollback()
        raise ValueError("A replacement request already exists for this appointment.") from exc
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def patient_appointment_category(item, today=None):
    """Classify a patient's own appointment row for dashboard filtering."""
    today = today or date.today()
    status = item.get("status", "")
    if status == "Completed":
        return "Completed"
    if status in {"Pending", "Accepted"}:
        try:
            appointment_day = date.fromisoformat(item.get("preferred_date", ""))
        except (TypeError, ValueError):
            return "Past / closed"
        return "Upcoming" if appointment_day >= today else "Past / closed"
    return "Past / closed"


def _patient_requests(patient_id, factory):
    conn = _db(factory)
    try:
        rows = conn.execute("""
            SELECT r.request_id, r.professional_user_id, r.preferred_date, r.preferred_time, r.scheduling_note,
                   r.status, r.cancel_reason, r.reschedule_date, r.reschedule_time,
                   r.reschedule_status, a.full_name AS professional_name, a.professional_type
            FROM secure_appointment_requests r
            JOIN professional_applications a ON a.user_id = r.professional_user_id
            WHERE r.patient_user_id = ? ORDER BY r.created_at DESC
        """, (patient_id,)).fetchall()
        return [dict(row) for row in rows]
    finally:
        conn.close()


def list_professional_calendar(professional_id, start_date, end_date, factory):
    """Return only this verified professional's accepted appointments in a date range."""
    if isinstance(start_date, str):
        start_date = date.fromisoformat(start_date)
    if isinstance(end_date, str):
        end_date = date.fromisoformat(end_date)
    if start_date > end_date:
        raise ValueError("Calendar start date must be on or before its end date.")
    conn = _db(factory)
    try:
        if not _verified_professional(conn, professional_id):
            return []
        rows = conn.execute("""
            SELECT r.request_id, r.patient_user_id, r.preferred_date,
                   r.preferred_time, r.status, u.display_name AS patient_name
            FROM secure_appointment_requests r
            JOIN users u ON u.id = r.patient_user_id
            WHERE r.professional_user_id = ?
              AND r.status = 'Accepted'
              AND r.preferred_date >= ? AND r.preferred_date <= ?
            ORDER BY r.preferred_date, r.preferred_time
        """, (professional_id, start_date.isoformat(), end_date.isoformat())).fetchall()
        visible = []
        for row in rows:
            if not _active_scope(conn, row["patient_user_id"], professional_id):
                continue
            item = dict(row)
            item.pop("patient_user_id", None)
            visible.append(item)
        return visible
    finally:
        conn.close()


def _professional_requests(professional_id, factory):
    conn = _db(factory)
    try:
        if not _verified_professional(conn, professional_id):
            return []
        rows = conn.execute("""
            SELECT r.request_id, r.patient_user_id, r.preferred_date,
                   r.preferred_time, r.scheduling_note, r.status,
                   r.reschedule_date, r.reschedule_time, r.reschedule_status,
                   u.display_name AS patient_name
            FROM secure_appointment_requests r
            JOIN users u ON u.id = r.patient_user_id
            WHERE r.professional_user_id = ? ORDER BY r.created_at DESC
        """, (professional_id,)).fetchall()
        visible = []
        for row in rows:
            if not _active_scope(conn, row["patient_user_id"], professional_id):
                continue
            item = dict(row)
            item.pop("patient_user_id", None)
            visible.append(item)
        return visible
    finally:
        conn.close()


def respond_request(request_id, professional_id, status, factory):
    if status not in {"Accepted", "Declined"}:
        raise ValueError("Invalid response.")
    conn = _db(factory)
    try:
        row = conn.execute("""
            SELECT patient_user_id FROM secure_appointment_requests
            WHERE request_id = ? AND professional_user_id = ? AND status = 'Pending'
        """, (request_id, professional_id)).fetchone()
        if not row:
            return False
        if not _verified_professional(conn, professional_id):
            raise ValueError("A verified, active professional account is required.")
        if not _active_scope(conn, row["patient_user_id"], professional_id):
            raise ValueError("The appointment-coordination consent is no longer active.")
        appointment = conn.execute("""
            SELECT preferred_date, preferred_time FROM secure_appointment_requests
            WHERE request_id = ?
        """, (request_id,)).fetchone()
        if _valid_clock(appointment["preferred_time"]):
            conflict = conn.execute("""
                SELECT 1 FROM secure_appointment_requests
                WHERE professional_user_id = ? AND preferred_date = ?
                  AND preferred_time = ? AND status = 'Accepted'
                  AND request_id != ? LIMIT 1
            """, (professional_id, appointment["preferred_date"],
                  appointment["preferred_time"], request_id)).fetchone()
            if conflict:
                raise ValueError("That appointment time has already been booked.")
        cur = conn.execute("""
            UPDATE secure_appointment_requests
            SET status = ?, updated_at = CURRENT_TIMESTAMP
            WHERE request_id = ? AND professional_user_id = ? AND status = 'Pending'
        """, (status, request_id, professional_id))
        if cur.rowcount == 1:
            message = (
                "Your appointment request was accepted."
                if status == "Accepted"
                else "Your appointment request was declined."
            )
            _record_appointment_event(
                conn, request_id, professional_id, "Professional response",
                "Pending", status, row["patient_user_id"], message
            )
        conn.commit()
        return cur.rowcount == 1
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()




CANCEL_REASONS = [
    "Plans changed",
    "I am no longer available",
    "I found another appointment",
    "Other scheduling reason",
]


def request_reschedule(request_id, patient_id, new_date, new_time, factory):
    if new_date < date.today() or new_date > date.today() + timedelta(days=90):
        raise ValueError("Choose a new date within the next 90 days.")
    exact_time = _valid_clock(new_time)
    if new_time not in {"Flexible", "Morning", "Afternoon", "Evening"} and not exact_time:
        raise ValueError("Choose a valid time preference.")
    conn = _db(factory)
    try:
        row = conn.execute("""
            SELECT professional_user_id, status FROM secure_appointment_requests
            WHERE request_id = ? AND patient_user_id = ?
        """, (request_id, patient_id)).fetchone()
        if not row or row["status"] != "Accepted":
            raise ValueError("Only an accepted appointment can be rescheduled.")
        if not _active_scope(conn, patient_id, row["professional_user_id"]):
            raise ValueError("The appointment-coordination consent is no longer active.")
        if exact_time:
            inside = conn.execute("""
                SELECT 1 FROM professional_weekly_availability
                WHERE professional_user_id = ? AND weekday = ? AND active = 1
                  AND start_time <= ? AND end_time > ?
                LIMIT 1
            """, (row["professional_user_id"], new_date.weekday(), new_time, new_time)).fetchone()
            if not inside:
                raise ValueError("Choose a reschedule time inside the professional's published availability.")
            occupied = conn.execute("""
                SELECT 1 FROM secure_appointment_requests
                WHERE professional_user_id = ? AND preferred_date = ?
                  AND preferred_time = ? AND status = 'Accepted'
                  AND request_id != ?
                LIMIT 1
            """, (row["professional_user_id"], new_date.isoformat(), new_time, request_id)).fetchone()
            if occupied:
                raise ValueError("That reschedule time has already been booked.")
        cur = conn.execute("""
            UPDATE secure_appointment_requests
            SET reschedule_date = ?, reschedule_time = ?,
                reschedule_status = 'Pending', updated_at = CURRENT_TIMESTAMP
            WHERE request_id = ? AND patient_user_id = ? AND status = 'Accepted'
        """, (new_date.isoformat(), new_time, request_id, patient_id))
        if cur.rowcount == 1:
            _record_appointment_event(
                conn, request_id, patient_id, "Reschedule requested",
                "Accepted", "Reschedule pending", row["professional_user_id"],
                "A patient requested a reschedule for an accepted appointment."
            )
        conn.commit()
        return cur.rowcount == 1
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def respond_reschedule(request_id, professional_id, accept, factory):
    conn = _db(factory)
    try:
        row = conn.execute("""
            SELECT patient_user_id, reschedule_date, reschedule_time
            FROM secure_appointment_requests
            WHERE request_id = ? AND professional_user_id = ?
              AND status = 'Accepted' AND reschedule_status = 'Pending'
        """, (request_id, professional_id)).fetchone()
        if not row:
            return False
        if not _verified_professional(conn, professional_id):
            raise ValueError("A verified, active professional account is required.")
        if not _active_scope(conn, row["patient_user_id"], professional_id):
            raise ValueError("The appointment-coordination consent is no longer active.")
        if accept and _valid_clock(row["reschedule_time"]):
            inside = conn.execute("""
                SELECT 1 FROM professional_weekly_availability
                WHERE professional_user_id = ? AND weekday = ? AND active = 1
                  AND start_time <= ? AND end_time > ?
                LIMIT 1
            """, (professional_id, date.fromisoformat(row["reschedule_date"]).weekday(),
                  row["reschedule_time"], row["reschedule_time"])).fetchone()
            if not inside:
                raise ValueError("The requested reschedule time is no longer in published availability.")
            conflict = conn.execute("""
                SELECT 1 FROM secure_appointment_requests
                WHERE professional_user_id = ? AND preferred_date = ?
                  AND preferred_time = ? AND status = 'Accepted'
                  AND request_id != ? LIMIT 1
            """, (professional_id, row["reschedule_date"],
                  row["reschedule_time"], request_id)).fetchone()
            if conflict:
                raise ValueError("That reschedule time has already been booked.")
        if accept:
            conn.execute("""
                UPDATE secure_appointment_requests
                SET preferred_date = reschedule_date,
                    preferred_time = reschedule_time,
                    reschedule_date = NULL, reschedule_time = NULL,
                    reschedule_status = 'Accepted',
                    updated_at = CURRENT_TIMESTAMP
                WHERE request_id = ? AND professional_user_id = ?
            """, (request_id, professional_id))
            msg = "Your appointment reschedule request was accepted."
        else:
            conn.execute("""
                UPDATE secure_appointment_requests
                SET reschedule_date = NULL, reschedule_time = NULL,
                    reschedule_status = 'Declined',
                    updated_at = CURRENT_TIMESTAMP
                WHERE request_id = ? AND professional_user_id = ?
            """, (request_id, professional_id))
            msg = "Your appointment reschedule request was declined."
        _record_appointment_event(
            conn, request_id, professional_id,
            "Reschedule approved" if accept else "Reschedule declined",
            "Accepted", "Accepted", row["patient_user_id"], msg
        )
        conn.commit()
        return True
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()



def mark_request_completed(request_id, professional_id, factory):
    conn = _db(factory)
    try:
        row = conn.execute("""
            SELECT patient_user_id, preferred_date FROM secure_appointment_requests
            WHERE request_id = ? AND professional_user_id = ? AND status = 'Accepted'
        """, (request_id, professional_id)).fetchone()
        if not row:
            return False
        if not _verified_professional(conn, professional_id):
            raise ValueError("A verified, active professional account is required.")
        if not _active_scope(conn, row["patient_user_id"], professional_id):
            raise ValueError("The appointment-coordination consent is no longer active.")
        if row["preferred_date"] > date.today().isoformat():
            raise ValueError("An appointment cannot be marked complete before its scheduled date.")
        cur = conn.execute("""
            UPDATE secure_appointment_requests
            SET status = 'Completed', updated_at = CURRENT_TIMESTAMP
            WHERE request_id = ? AND professional_user_id = ? AND status = 'Accepted'
        """, (request_id, professional_id))
        if cur.rowcount == 1:
            _record_appointment_event(
                conn, request_id, professional_id, "Appointment completed",
                "Accepted", "Completed", row["patient_user_id"],
                "Your appointment has been marked completed."
            )
        conn.commit()
        return cur.rowcount == 1
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def cancel_request(request_id, patient_id, reason, factory):
    if reason not in CANCEL_REASONS:
        raise ValueError("Choose a cancellation reason.")
    conn = _db(factory)
    try:
        prior = conn.execute("""
            SELECT professional_user_id, status
            FROM secure_appointment_requests
            WHERE request_id = ? AND patient_user_id = ?
              AND status IN ('Pending', 'Accepted')
        """, (request_id, patient_id)).fetchone()
        if not prior:
            return False
        cur = conn.execute("""
            UPDATE secure_appointment_requests
            SET status = 'Cancelled', cancel_reason = ?,
                updated_at = CURRENT_TIMESTAMP
            WHERE request_id = ? AND patient_user_id = ?
              AND status IN ('Pending', 'Accepted')
        """, (reason, request_id, patient_id))
        if cur.rowcount == 1:
            _record_appointment_event(
                conn, request_id, patient_id, "Appointment cancelled",
                prior["status"], "Cancelled", prior["professional_user_id"],
                "A patient cancelled an appointment request."
            )
        conn.commit()
        return cur.rowcount == 1
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()



def render_secure_appointment_requests(user, factory):
    user_id = str(user.get("id", "")) if user else ""
    if not user_id:
        st.info("Please sign in first.")
        return
    init_secure_appointments(factory)
    st.title("Secure Appointment Requests")
    st.caption("Scheduling only. Secure chat and medical-record sharing are not enabled.")
    st.warning("Requests require active appointment-coordination consent and a verified professional. Only predefined scheduling messages are allowed; do not send health details. This is not an emergency service.")

    unread_count = count_unread_appointment_notifications(user_id, factory)
    st.subheader("Appointment notifications")
    st.caption(f"{unread_count} unread notification(s)")
    if unread_count and st.button("Mark all as read", key="appt_notice_read_all"):
        mark_all_appointment_notifications_read(user_id, factory)
        st.rerun()
    notification_filter = st.selectbox(
        "Notification history",
        ["All", "Unread", "Read"],
        key="appointment_notification_filter",
    )
    filter_key = notification_filter.lower()
    notifications = list_appointment_notifications(
        user_id, factory, status=filter_key
    )
    if notifications:
        for notification in notifications:
            with st.container(border=True):
                st.write(notification["message"])
                st.caption(notification["created_at"])
                if not notification["read_at"]:
                    if st.button("Mark as read", key="appt_notice_read_" + str(notification["notification_id"])):
                        mark_appointment_notification_read(notification["notification_id"], user_id, factory)
                        st.rerun()

    professionals = eligible_professionals(user_id, factory)
    if professionals:
        labels = {f"{p['full_name']} · {p['professional_type']}": p["professional_id"] for p in professionals}
        with st.form("secure_appointment_request_form"):
            chosen = st.selectbox("Professional", list(labels))
            when = st.date_input("Preferred date", value=date.today() + timedelta(days=1), min_value=date.today(), max_value=date.today() + timedelta(days=90))
            bookable_slots = available_slots_for_date(labels[chosen], when, factory)
            if bookable_slots:
                time_pref = st.selectbox("Available appointment start time", bookable_slots)
            else:
                time_pref = st.selectbox("Preferred time", ["Flexible", "Morning", "Afternoon", "Evening"])
                st.caption("No published slots for this date. This is a time preference only; the professional must confirm availability.")
            note = st.selectbox("Scheduling message (optional)", sorted(ALLOWED_SCHEDULING_NOTES))
            sent = st.form_submit_button("Send appointment request")
        if sent:
            try:
                ref = create_request(user_id, labels[chosen], when, time_pref, note, factory)
                st.success("Appointment request sent.")
                st.caption("Reference: " + ref)
                st.rerun()
            except ValueError as exc:
                st.error(str(exc))
            except sqlite3.Error:
                st.error("The request could not be saved. Please try again.")
    else:
        st.info("No professional has an active appointment-coordination consent from you. Grant that specific consent in Patient Consent Centre first.")

    st.subheader("My appointment dashboard")
    patient_requests = _patient_requests(user_id, factory)
    categories = ["All", "Upcoming", "Completed", "Past / closed"]
    counts = {
        category: sum(
            1 for request in patient_requests
            if category == "All" or patient_appointment_category(request) == category
        )
        for category in categories
    }
    summary_cols = st.columns(3)
    for column, category in zip(summary_cols, ["Upcoming", "Completed", "Past / closed"]):
        with column:
            st.metric(category, counts[category])
    selected_category = st.selectbox(
        "Filter appointments", categories, key="patient_appointment_filter"
    )
    visible_requests = [
        item for item in patient_requests
        if selected_category == "All"
        or patient_appointment_category(item) == selected_category
    ]
    if not visible_requests:
        st.info("No appointments in this category yet.")
    for item in visible_requests:
        with st.container(border=True):
            st.write("**" + item["professional_name"] + " · " + item["professional_type"] + "**")
            st.write(item["preferred_date"] + " · " + item["preferred_time"] + " · " + item["status"])
            schedule = list_professional_availability(
                item["professional_user_id"], factory, patient_id=user_id
            )
            if schedule:
                with st.expander("Professional's weekly availability"):
                    for slot in schedule:
                        st.write(
                            WEEKDAY_LABELS[slot["weekday"]] + " · "
                            + slot["start_time"] + "–" + slot["end_time"]
                        )
                    st.caption("These are recurring availability windows, not confirmed appointment slots. The professional must accept your request.")
            if item["status"] == "Professional unavailable":
                st.warning(
                    "This professional is currently unavailable on NeuroLens. "
                    "No appointment or private information has been transferred."
                )
                alternatives = [
                    p for p in professionals
                    if p["professional_id"] != item["professional_user_id"]
                ]
                if alternatives:
                    alternative_labels = {
                        f"{p['full_name']} · {p['professional_type']}": p["professional_id"]
                        for p in alternatives
                    }
                    with st.expander("Request a replacement with another professional"):
                        st.caption(
                            "Only professionals with your separate, active appointment-coordination "
                            "consent are listed. You choose whether to send a new request."
                        )
                        with st.form("replacement_form_" + item["request_id"]):
                            replacement_label = st.selectbox(
                                "Choose another professional",
                                list(alternative_labels),
                                key="replacement_prof_" + item["request_id"],
                            )
                            replacement_date = st.date_input(
                                "Preferred date",
                                value=date.today() + timedelta(days=1),
                                min_value=date.today(),
                                max_value=date.today() + timedelta(days=90),
                                key="replacement_date_" + item["request_id"],
                            )
                            replacement_time = st.selectbox(
                                "Preferred time",
                                ["Flexible", "Morning", "Afternoon", "Evening"],
                                key="replacement_time_" + item["request_id"],
                            )
                            replacement_note = st.selectbox(
                                "Scheduling message",
                                sorted(ALLOWED_SCHEDULING_NOTES),
                                key="replacement_note_" + item["request_id"],
                            )
                            replacement_sent = st.form_submit_button("Send new appointment request")
                        if replacement_sent:
                            try:
                                new_ref = create_replacement_request(
                                    user_id, item["request_id"],
                                    alternative_labels[replacement_label],
                                    replacement_date, replacement_time,
                                    replacement_note, factory,
                                )
                                st.success("New appointment request sent. The original unavailable request remains in your history.")
                                st.caption("New reference: " + new_ref)
                                st.rerun()
                            except ValueError as exc:
                                st.error(str(exc))
                            except sqlite3.Error:
                                st.error("The replacement request could not be saved. Please try again.")
                else:
                    st.info(
                        "No alternative verified professional with your active appointment consent is available. "
                        "You can review Patient Consent Centre and grant consent separately if you choose."
                    )
            with st.expander("Appointment history"):
                history = list_appointment_history(item["request_id"], user_id, factory)
                if history:
                    for event in history:
                        label = event["event_type"]
                        if event["previous_status"] or event["new_status"]:
                            label += " · " + event["previous_status"] + " → " + event["new_status"]
                        st.write(label)
                        st.caption(event["created_at"])
                else:
                    st.caption("No status history is available for this request.")
            if item["scheduling_note"]:
                st.caption(item["scheduling_note"])
            if item["status"] in {"Pending", "Accepted"}:
                with st.expander("Cancel appointment request"):
                    reason = st.selectbox("Reason", CANCEL_REASONS, key="cancel_reason_" + item["request_id"])
                    if st.button("Confirm cancellation", key="cancel_appt_" + item["request_id"]):
                        try:
                            if cancel_request(item["request_id"], user_id, reason, factory):
                                st.success("Request cancelled.")
                                st.rerun()
                            else:
                                st.info("This request can no longer be cancelled.")
                        except ValueError as exc:
                            st.error(str(exc))
            if item["status"] == "Accepted":
                with st.expander("Request a new appointment time"):
                    new_date = st.date_input(
                        "New preferred date", value=date.today() + timedelta(days=1),
                        min_value=date.today(), max_value=date.today() + timedelta(days=90),
                        key="reschedule_date_" + item["request_id"]
                    )
                    reschedule_slots = available_slots_for_date(
                        item["professional_user_id"], new_date, factory,
                        exclude_request_id=item["request_id"]
                    )
                    if reschedule_slots:
                        new_time = st.selectbox(
                            "Available reschedule start time", reschedule_slots,
                            key="reschedule_time_" + item["request_id"]
                        )
                    else:
                        new_time = st.selectbox(
                            "New preferred time", ["Flexible", "Morning", "Afternoon", "Evening"],
                            key="reschedule_time_" + item["request_id"]
                        )
                        st.caption("No published slot for this date. The professional must confirm any alternative time.")
                    if st.button("Send reschedule request", key="reschedule_send_" + item["request_id"]):
                        try:
                            if request_reschedule(item["request_id"], user_id, new_date, new_time, factory):
                                st.success("Reschedule request sent to the professional.")
                                st.rerun()
                        except ValueError as exc:
                            st.error(str(exc))
                if item["reschedule_status"]:
                    st.caption("Reschedule request status: " + item["reschedule_status"])

    conn = _db(factory)
    try:
        verified = _verified_professional(conn, user_id)
    finally:
        conn.close()
    if verified:
        st.divider()
        st.subheader("Manage your weekly availability")
        with st.expander("Add an available time window"):
            with st.form("professional_weekly_availability_form"):
                weekday_label = st.selectbox("Day", WEEKDAY_LABELS)
                time_options = [f"{hour:02d}:{minute:02d}" for hour in range(24) for minute in (0, 30)]
                start_time = st.selectbox("Start time", time_options, index=18)
                end_time = st.selectbox("End time", time_options, index=24)
                availability_saved = st.form_submit_button("Save availability")
            if availability_saved:
                try:
                    save_professional_availability(
                        user_id, WEEKDAY_LABELS.index(weekday_label),
                        start_time, end_time, factory
                    )
                    st.success("Weekly availability saved.")
                    st.rerun()
                except ValueError as exc:
                    st.error(str(exc))
        current_availability = list_professional_availability(user_id, factory)
        if current_availability:
            for slot in current_availability:
                left, right = st.columns([4, 1])
                with left:
                    st.write(
                        WEEKDAY_LABELS[slot["weekday"]] + " · "
                        + slot["start_time"] + "–" + slot["end_time"]
                    )
                with right:
                    if st.button("Remove", key="remove_availability_" + str(slot["availability_id"])):
                        delete_professional_availability(
                            slot["availability_id"], user_id, factory
                        )
                        st.rerun()
        else:
            st.caption("No weekly availability has been added yet.")

        st.subheader("Appointment calendar")
        today = date.today()
        week_start = today - timedelta(days=today.weekday())
        month_start = today.replace(day=1)
        if month_start.month == 12:
            next_month = month_start.replace(year=month_start.year + 1, month=1)
        else:
            next_month = month_start.replace(month=month_start.month + 1)
        month_end = next_month - timedelta(days=1)
        st.caption("In-app reminders are shown here when upcoming accepted appointments are within 7 days. No SMS, email, or background push reminder is sent.")
        upcoming = list_professional_calendar(
            user_id, today, today + timedelta(days=7), factory
        )
        if upcoming:
            st.subheader("Upcoming appointment reminders")
            for appointment in upcoming:
                st.info(
                    appointment["preferred_date"] + " · "
                    + appointment["preferred_time"] + " · "
                    + appointment["patient_name"]
                )

        st.subheader("Custom date filter")
        filter_left, filter_right = st.columns(2)
        with filter_left:
            filter_start = st.date_input(
                "From date", value=today, key="calendar_filter_start"
            )
        with filter_right:
            filter_end = st.date_input(
                "To date", value=today + timedelta(days=30), key="calendar_filter_end"
            )
        if filter_start > filter_end:
            st.error("The start date must be on or before the end date.")
        else:
            filtered = list_professional_calendar(
                user_id, filter_start, filter_end, factory
            )
            st.caption("Custom range · " + str(len(filtered)) + " accepted appointment(s)")
            for appointment in filtered:
                with st.expander(
                    appointment["preferred_date"] + " · "
                    + appointment["preferred_time"] + " · "
                    + appointment["patient_name"]
                ):
                    st.write("Status: " + appointment["status"])
                    st.caption("Appointment reference: " + appointment["request_id"])

        calendar_tabs = st.tabs(["Daily", "Weekly", "Monthly"])
        calendar_ranges = [
            (today, today),
            (week_start, week_start + timedelta(days=6)),
            (month_start, month_end),
        ]
        for calendar_tab, date_range, label in zip(
            calendar_tabs, calendar_ranges, ["Today", "This week", "This month"]
        ):
            with calendar_tab:
                appointments = list_professional_calendar(
                    user_id, date_range[0], date_range[1], factory
                )
                st.caption(label + " · " + str(len(appointments)) + " accepted appointment(s)")
                if appointments:
                    for appointment in appointments:
                        with st.expander(
                            appointment["preferred_date"] + " · "
                            + appointment["preferred_time"] + " · "
                            + appointment["patient_name"]
                        ):
                            st.write("Status: " + appointment["status"])
                            st.caption("Appointment reference: " + appointment["request_id"])
                else:
                    st.info("No accepted appointments in this period.")

        st.subheader("Requests received by your professional account")
        for item in _professional_requests(user_id, factory):
            with st.container(border=True):
                st.write("**" + item["patient_name"] + "**")
                st.write(item["preferred_date"] + " · " + item["preferred_time"] + " · " + item["status"])
                with st.expander("Scheduling history"):
                    history = list_appointment_history(
                        item["request_id"], user_id, factory
                    )
                    if history:
                        for event in history:
                            st.write(
                                event["created_at"] + " · " + event["event_type"]
                                + " · " + event["previous_status"] + " → "
                                + event["new_status"] + " · " + event["actor"]
                            )
                    else:
                        st.caption("No scheduling history is available.")
                if item["scheduling_note"]:
                    st.caption(item["scheduling_note"])
                if item["status"] == "Pending":
                    left, right = st.columns(2)
                    with left:
                        if st.button("Accept", key="accept_appt_" + item["request_id"]):
                            try:
                                if respond_request(item["request_id"], user_id, "Accepted", factory):
                                    st.success("Request accepted.")
                                    st.rerun()
                            except ValueError as exc:
                                st.error(str(exc))
                    with right:
                        if st.button("Decline", key="decline_appt_" + item["request_id"]):
                            try:
                                if respond_request(item["request_id"], user_id, "Declined", factory):
                                    st.info("Request declined.")
                                    st.rerun()
                            except ValueError as exc:
                                st.error(str(exc))
                if item["status"] == "Accepted":
                    if st.button("Mark appointment completed", key="complete_appt_" + item["request_id"]):
                        try:
                            if mark_request_completed(item["request_id"], user_id, factory):
                                st.success("Appointment marked completed.")
                                st.rerun()
                        except ValueError as exc:
                            st.error(str(exc))
                if item["status"] == "Accepted" and item["reschedule_status"] == "Pending":
                    st.write("**Requested new time:** " + str(item["reschedule_date"]) + " · " + str(item["reschedule_time"]))
                    left, right = st.columns(2)
                    with left:
                        if st.button("Approve new time", key="approve_reschedule_" + item["request_id"]):
                            try:
                                if respond_reschedule(item["request_id"], user_id, True, factory):
                                    st.success("New time approved.")
                                    st.rerun()
                            except ValueError as exc:
                                st.error(str(exc))
                    with right:
                        if st.button("Decline new time", key="decline_reschedule_" + item["request_id"]):
                            try:
                                if respond_reschedule(item["request_id"], user_id, False, factory):
                                    st.info("Reschedule request declined.")
                                    st.rerun()
                            except ValueError as exc:
                                st.error(str(exc))
