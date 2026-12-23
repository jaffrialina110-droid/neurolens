"""Authorization tests for consent-gated appointment requests.

Run with: python -m unittest discover -s tests -v
Uses isolated in-memory SQLite and synthetic accounts only.
"""
import json
import sqlite3
import unittest
from datetime import date, timedelta

from modules.patient_consent import init_consent_tables
from modules.secure_appointments import (
    _patient_requests,
    _professional_requests,
    available_slots_for_date,
    cancel_request,
    create_request,
    create_replacement_request,
    delete_professional_availability,
    init_secure_appointments,
    list_professional_availability,
    save_professional_availability,
    list_appointment_history,
    list_appointment_notifications,
    list_professional_calendar,
    patient_appointment_category,
    mark_appointment_notification_read,
    count_unread_appointment_notifications,
    mark_all_appointment_notifications_read,
    mark_request_completed,
    request_reschedule,
    respond_request,
    respond_reschedule,
)


class SecureAppointmentAuthorizationTests(unittest.TestCase):
    def setUp(self):
        self.db_uri = f"file:neurolens_appointments_{id(self)}?mode=memory&cache=shared"
        self.anchor = sqlite3.connect(self.db_uri, uri=True)
        self.anchor.row_factory = sqlite3.Row
        self.anchor.executescript("""
            CREATE TABLE users (
                id TEXT PRIMARY KEY,
                display_name TEXT NOT NULL,
                active INTEGER NOT NULL DEFAULT 1
            );
            CREATE TABLE professional_applications (
                user_id TEXT PRIMARY KEY,
                full_name TEXT NOT NULL,
                professional_type TEXT NOT NULL,
                status TEXT NOT NULL
            );
            INSERT INTO users(id, display_name, active) VALUES
                ('patient-a', 'Patient A', 1),
                ('patient-b', 'Patient B', 1),
                ('doctor-a', 'Doctor A', 1),
                ('doctor-b', 'Doctor B', 1);
            INSERT INTO professional_applications(
                user_id, full_name, professional_type, status
            ) VALUES
                ('doctor-a', 'Doctor A', 'Doctor', 'Verified'),
                ('doctor-b', 'Doctor B', 'Therapist', 'Verified');
        """)
        self.anchor.commit()
        init_consent_tables(self.factory)
        init_secure_appointments(self.factory)

    def tearDown(self):
        self.anchor.close()

    def factory(self):
        conn = sqlite3.connect(self.db_uri, uri=True)
        conn.row_factory = sqlite3.Row
        return conn

    def add_consent(self, patient="patient-a", doctor="doctor-a",
                    purposes=None, expiry=None, status="Active"):
        purposes = purposes or ["appointment_coordination"]
        expiry = expiry or date.today() + timedelta(days=30)
        conn = self.factory()
        try:
            conn.execute("""
                INSERT INTO patient_professional_consents
                (consent_id, patient_user_id, professional_user_id,
                 purposes_json, expires_on, status)
                VALUES (?, ?, ?, ?, ?, ?)
            """, (
                f"consent-{patient}-{doctor}", patient, doctor,
                json.dumps(purposes), expiry.isoformat(), status,
            ))
            conn.commit()
        finally:
            conn.close()

    def create(self, patient="patient-a", doctor="doctor-a"):
        return create_request(
            patient, doctor, date.today() + timedelta(days=2),
            "Afternoon", "No additional note", self.factory,
        )


    def test_reschedule_exact_time_must_be_published(self):
        self.add_consent()
        appointment_day = date.today() + timedelta(days=2)
        original = create_request(
            "patient-a", "doctor-a", appointment_day, "Afternoon",
            "No additional note", self.factory
        )
        self.assertTrue(respond_request(original, "doctor-a", "Accepted", self.factory))
        with self.assertRaisesRegex(ValueError, "published availability"):
            request_reschedule(
                original, "patient-a", appointment_day + timedelta(days=1),
                "09:30", self.factory
            )

    def test_reschedule_rejects_already_booked_exact_slot(self):
        self.add_consent()
        self.add_consent(patient="patient-b")
        original_day = date.today() + timedelta(days=2)
        target_day = original_day + timedelta(days=1)
        save_professional_availability(
            "doctor-a", target_day.weekday(), "09:00", "11:00", self.factory
        )
        first = create_request(
            "patient-a", "doctor-a", original_day, "Afternoon",
            "No additional note", self.factory
        )
        second = create_request(
            "patient-b", "doctor-a", target_day, "09:30",
            "No additional note", self.factory
        )
        self.assertTrue(respond_request(first, "doctor-a", "Accepted", self.factory))
        self.assertTrue(respond_request(second, "doctor-a", "Accepted", self.factory))
        with self.assertRaisesRegex(ValueError, "already been booked"):
            request_reschedule(
                first, "patient-a", target_day, "09:30", self.factory
            )

    def test_professional_rechecks_slot_before_accepting_reschedule(self):
        self.add_consent()
        self.add_consent(patient="patient-b")
        original_day = date.today() + timedelta(days=2)
        target_day = original_day + timedelta(days=1)
        save_professional_availability(
            "doctor-a", target_day.weekday(), "09:00", "11:00", self.factory
        )
        original = create_request(
            "patient-a", "doctor-a", original_day, "Afternoon",
            "No additional note", self.factory
        )
        self.assertTrue(respond_request(original, "doctor-a", "Accepted", self.factory))
        self.assertTrue(request_reschedule(
            original, "patient-a", target_day, "09:30", self.factory
        ))
        # A competing accepted booking after the request must still be detected.
        competing = create_request(
            "patient-b", "doctor-a", target_day, "09:30",
            "No additional note", self.factory
        )
        self.assertTrue(respond_request(competing, "doctor-a", "Accepted", self.factory))
        with self.assertRaisesRegex(ValueError, "already been booked"):
            respond_reschedule(original, "doctor-a", True, self.factory)

    def test_patient_dashboard_categorizes_upcoming_completed_and_closed(self):
        today = date.today()
        self.assertEqual(patient_appointment_category({
            "status": "Pending",
            "preferred_date": (today + timedelta(days=2)).isoformat(),
        }, today), "Upcoming")
        self.assertEqual(patient_appointment_category({
            "status": "Accepted",
            "preferred_date": today.isoformat(),
        }, today), "Upcoming")
        self.assertEqual(patient_appointment_category({
            "status": "Completed",
            "preferred_date": today.isoformat(),
        }, today), "Completed")
        for status in ["Cancelled", "Declined", "Professional unavailable"]:
            self.assertEqual(patient_appointment_category({
                "status": status,
                "preferred_date": today.isoformat(),
            }, today), "Past / closed")

    def test_patient_dashboard_moves_past_uncompleted_appointment_to_closed(self):
        self.assertEqual(patient_appointment_category({
            "status": "Accepted",
            "preferred_date": (date.today() - timedelta(days=1)).isoformat(),
        }), "Past / closed")

    def test_professional_calendar_custom_date_filter_includes_range_boundaries(self):
        self.add_consent()
        first_day = date.today() + timedelta(days=3)
        last_day = date.today() + timedelta(days=5)
        first = create_request(
            "patient-a", "doctor-a", first_day, "Morning",
            "No additional note", self.factory
        )
        last = create_request(
            "patient-a", "doctor-a", last_day, "Evening",
            "No additional note", self.factory
        )
        self.assertTrue(respond_request(first, "doctor-a", "Accepted", self.factory))
        self.assertTrue(respond_request(last, "doctor-a", "Accepted", self.factory))
        rows = list_professional_calendar(
            "doctor-a", first_day, last_day, self.factory
        )
        self.assertEqual(
            {row["request_id"] for row in rows}, {first, last}
        )

    def test_professional_calendar_rejects_reversed_custom_date_range(self):
        with self.assertRaisesRegex(ValueError, "on or before"):
            list_professional_calendar(
                "doctor-a", date.today() + timedelta(days=5),
                date.today() + timedelta(days=2), self.factory
            )

    def test_professional_calendar_returns_only_accepted_appointments_in_range(self):
        self.add_consent("patient-a", "doctor-a")
        self.add_consent("patient-b", "doctor-b")
        today = date.today()
        doctor_a_request = create_request(
            "patient-a", "doctor-a", today + timedelta(days=2),
            "Morning", "No additional note", self.factory
        )
        doctor_b_request = create_request(
            "patient-b", "doctor-b", today + timedelta(days=2),
            "Morning", "No additional note", self.factory
        )
        self.assertTrue(respond_request(
            doctor_a_request, "doctor-a", "Accepted", self.factory
        ))
        self.assertTrue(respond_request(
            doctor_b_request, "doctor-b", "Accepted", self.factory
        ))
        rows = list_professional_calendar(
            "doctor-a", today, today + timedelta(days=7), self.factory
        )
        self.assertEqual([row["request_id"] for row in rows], [doctor_a_request])
        self.assertEqual(rows[0]["patient_name"], "Patient A")

    def test_professional_calendar_excludes_pending_and_out_of_range_appointments(self):
        self.add_consent()
        today = date.today()
        pending = create_request(
            "patient-a", "doctor-a", today + timedelta(days=2),
            "Morning", "No additional note", self.factory
        )
        outside = create_request(
            "patient-a", "doctor-a", today + timedelta(days=10),
            "Afternoon", "No additional note", self.factory
        )
        self.assertTrue(respond_request(
            outside, "doctor-a", "Accepted", self.factory
        ))
        rows = list_professional_calendar(
            "doctor-a", today, today + timedelta(days=7), self.factory
        )
        self.assertEqual(rows, [])

    def test_unverified_professional_cannot_read_calendar(self):
        self.add_consent()
        request_id = self.create()
        self.assertTrue(respond_request(
            request_id, "doctor-a", "Accepted", self.factory
        ))
        conn = self.factory()
        try:
            conn.execute(
                "UPDATE professional_applications SET status='Suspended' WHERE user_id='doctor-a'"
            )
            conn.commit()
        finally:
            conn.close()
        self.assertEqual(
            list_professional_calendar(
                "doctor-a", date.today(), date.today() + timedelta(days=7), self.factory
            ),
            [],
        )

    def test_patient_can_request_a_published_exact_time_slot(self):
        self.add_consent()
        appointment_day = date.today() + timedelta(days=2)
        save_professional_availability(
            "doctor-a", appointment_day.weekday(), "09:00", "11:00", self.factory
        )
        slots = available_slots_for_date("doctor-a", appointment_day, self.factory)
        self.assertEqual(slots, ["09:00", "09:30", "10:00", "10:30"])
        request_id = create_request(
            "patient-a", "doctor-a", appointment_day, "09:30",
            "No additional note", self.factory
        )
        self.assertTrue(request_id)

    def test_exact_time_must_be_inside_published_availability(self):
        self.add_consent()
        appointment_day = date.today() + timedelta(days=2)
        with self.assertRaisesRegex(ValueError, "published availability"):
            create_request(
                "patient-a", "doctor-a", appointment_day, "09:30",
                "No additional note", self.factory
            )

    def test_professional_cannot_accept_two_requests_for_same_exact_slot(self):
        self.add_consent()
        self.add_consent(patient="patient-b")
        appointment_day = date.today() + timedelta(days=2)
        save_professional_availability(
            "doctor-a", appointment_day.weekday(), "09:00", "11:00", self.factory
        )
        first = create_request(
            "patient-a", "doctor-a", appointment_day, "09:30",
            "No additional note", self.factory
        )
        second = create_request(
            "patient-b", "doctor-a", appointment_day, "09:30",
            "No additional note", self.factory
        )
        self.assertTrue(respond_request(first, "doctor-a", "Accepted", self.factory))
        with self.assertRaisesRegex(ValueError, "already been booked"):
            respond_request(second, "doctor-a", "Accepted", self.factory)

    def test_database_rejects_duplicate_accepted_exact_time_slot(self):
        self.add_consent()
        self.add_consent(patient="patient-b")
        appointment_day = date.today() + timedelta(days=2)
        save_professional_availability(
            "doctor-a", appointment_day.weekday(), "09:00", "11:00", self.factory
        )
        first = create_request(
            "patient-a", "doctor-a", appointment_day, "09:30",
            "No additional note", self.factory
        )
        second = create_request(
            "patient-b", "doctor-a", appointment_day, "09:30",
            "No additional note", self.factory
        )
        self.assertTrue(respond_request(first, "doctor-a", "Accepted", self.factory))
        conn = self.factory()
        try:
            with self.assertRaises(sqlite3.IntegrityError):
                conn.execute(
                    "UPDATE secure_appointment_requests SET status='Accepted' WHERE request_id=?",
                    (second,),
                )
        finally:
            conn.close()

    def test_database_rejects_reschedule_into_an_accepted_slot(self):
        self.add_consent()
        self.add_consent(patient="patient-b")
        original_day = date.today() + timedelta(days=2)
        target_day = original_day + timedelta(days=1)
        save_professional_availability(
            "doctor-a", target_day.weekday(), "09:00", "11:00", self.factory
        )
        moving = create_request(
            "patient-a", "doctor-a", original_day, "Afternoon",
            "No additional note", self.factory
        )
        booked = create_request(
            "patient-b", "doctor-a", target_day, "09:30",
            "No additional note", self.factory
        )
        self.assertTrue(respond_request(moving, "doctor-a", "Accepted", self.factory))
        self.assertTrue(respond_request(booked, "doctor-a", "Accepted", self.factory))
        conn = self.factory()
        try:
            with self.assertRaises(sqlite3.IntegrityError):
                conn.execute(
                    """
                    UPDATE secure_appointment_requests
                    SET preferred_date = ?, preferred_time = ?
                    WHERE request_id = ?
                    """,
                    (target_day.isoformat(), "09:30", moving),
                )
        finally:
            conn.close()

    def test_verified_professional_can_save_and_remove_weekly_availability(self):
        self.assertTrue(save_professional_availability(
            "doctor-a", 0, "09:00", "12:00", self.factory
        ))
        rows = list_professional_availability("doctor-a", self.factory)
        self.assertEqual(len(rows), 1)
        self.assertEqual((rows[0]["weekday"], rows[0]["start_time"], rows[0]["end_time"]),
                         (0, "09:00", "12:00"))
        self.assertTrue(delete_professional_availability(
            rows[0]["availability_id"], "doctor-a", self.factory
        ))
        self.assertEqual(list_professional_availability("doctor-a", self.factory), [])

    def test_availability_rejects_invalid_or_overlapping_windows(self):
        with self.assertRaisesRegex(ValueError, "later"):
            save_professional_availability(
                "doctor-a", 1, "13:00", "12:00", self.factory
            )
        with self.assertRaisesRegex(ValueError, "half-hour"):
            save_professional_availability(
                "doctor-a", 1, "09:15", "12:00", self.factory
            )
        save_professional_availability(
            "doctor-a", 1, "09:00", "12:00", self.factory
        )
        with self.assertRaisesRegex(ValueError, "overlaps"):
            save_professional_availability(
                "doctor-a", 1, "11:00", "14:00", self.factory
            )

    def test_only_verified_active_professional_can_manage_availability(self):
        conn = self.factory()
        try:
            conn.execute(
                "UPDATE professional_applications SET status='Pending review' WHERE user_id='doctor-a'"
            )
            conn.commit()
        finally:
            conn.close()
        with self.assertRaisesRegex(ValueError, "verified"):
            save_professional_availability(
                "doctor-a", 2, "09:00", "10:00", self.factory
            )

    def test_patient_can_view_schedule_only_with_active_appointment_consent(self):
        save_professional_availability(
            "doctor-a", 2, "10:00", "13:00", self.factory
        )
        self.assertEqual(
            list_professional_availability("doctor-a", self.factory, patient_id="patient-a"),
            []
        )
        self.add_consent()
        visible = list_professional_availability(
            "doctor-a", self.factory, patient_id="patient-a"
        )
        self.assertEqual(len(visible), 1)
        self.assertEqual(visible[0]["start_time"], "10:00")
        self.assertEqual(
            list_professional_availability("doctor-a", self.factory, patient_id="patient-b"),
            []
        )

    def test_patient_can_request_replacement_with_separately_consented_professional(self):
        self.add_consent(doctor="doctor-a")
        self.add_consent(doctor="doctor-b")
        original_id = self.create(doctor="doctor-a")
        conn = self.factory()
        try:
            conn.execute(
                "UPDATE secure_appointment_requests SET status='Professional unavailable' "
                "WHERE request_id=?",
                (original_id,),
            )
            conn.commit()
        finally:
            conn.close()
        replacement_id = create_replacement_request(
            "patient-a", original_id, "doctor-b",
            date.today() + timedelta(days=5), "Morning",
            "No additional note", self.factory,
        )
        self.assertTrue(replacement_id)
        rows = _patient_requests("patient-a", self.factory)
        replacement = next(row for row in rows if row["request_id"] == replacement_id)
        self.assertEqual(replacement["professional_user_id"], "doctor-b")
        self.assertEqual(replacement["status"], "Pending")

    def test_replacement_does_not_work_without_new_professional_consent(self):
        self.add_consent(doctor="doctor-a")
        original_id = self.create(doctor="doctor-a")
        conn = self.factory()
        try:
            conn.execute(
                "UPDATE secure_appointment_requests SET status='Professional unavailable' "
                "WHERE request_id=?",
                (original_id,),
            )
            conn.commit()
        finally:
            conn.close()
        with self.assertRaisesRegex(ValueError, "consent"):
            create_replacement_request(
                "patient-a", original_id, "doctor-b",
                date.today() + timedelta(days=5), "Morning",
                "No additional note", self.factory,
            )

    def test_replacement_requires_patient_ownership_and_unavailable_original(self):
        self.add_consent(doctor="doctor-a")
        self.add_consent(doctor="doctor-b")
        original_id = self.create(doctor="doctor-a")
        with self.assertRaisesRegex(ValueError, "unavailable"):
            create_replacement_request(
                "patient-a", original_id, "doctor-b",
                date.today() + timedelta(days=5), "Morning",
                "No additional note", self.factory,
            )
        with self.assertRaisesRegex(ValueError, "unavailable"):
            create_replacement_request(
                "patient-b", original_id, "doctor-b",
                date.today() + timedelta(days=5), "Morning",
                "No additional note", self.factory,
            )

    def test_only_one_replacement_can_be_created_for_original_request(self):
        self.add_consent(doctor="doctor-a")
        self.add_consent(doctor="doctor-b")
        original_id = self.create(doctor="doctor-a")
        conn = self.factory()
        try:
            conn.execute(
                "UPDATE secure_appointment_requests SET status='Professional unavailable' "
                "WHERE request_id=?",
                (original_id,),
            )
            conn.commit()
        finally:
            conn.close()
        args = (
            "patient-a", original_id, "doctor-b",
            date.today() + timedelta(days=5), "Morning",
            "No additional note", self.factory,
        )
        create_replacement_request(*args)
        with self.assertRaisesRegex(ValueError, "already exists"):
            create_replacement_request(*args)


    def test_professional_acceptance_creates_patient_notification_and_history(self):
        self.add_consent()
        request_id = self.create()
        self.assertTrue(respond_request(request_id, "doctor-a", "Accepted", self.factory))
        notices = list_appointment_notifications("patient-a", self.factory)
        self.assertEqual(len(notices), 1)
        self.assertIn("accepted", notices[0]["message"])
        history = list_appointment_history(request_id, "patient-a", self.factory)
        self.assertEqual([event["event_type"] for event in history],
                         ["Request created", "Professional response"])
        self.assertEqual(history[-1]["new_status"], "Accepted")

    def test_decline_notification_is_private_and_read_state_is_owner_scoped(self):
        self.add_consent()
        request_id = self.create()
        self.assertTrue(respond_request(request_id, "doctor-a", "Declined", self.factory))
        notices = list_appointment_notifications("patient-a", self.factory)
        self.assertIn("declined", notices[0]["message"])
        self.assertFalse(mark_appointment_notification_read(
            notices[0]["notification_id"], "patient-b", self.factory
        ))
        self.assertTrue(mark_appointment_notification_read(
            notices[0]["notification_id"], "patient-a", self.factory
        ))
        self.assertIsNotNone(
            list_appointment_notifications("patient-a", self.factory)[0]["read_at"]
        )

    def test_patient_cannot_read_another_patients_appointment_history(self):
        self.add_consent()
        request_id = self.create()
        self.assertEqual(list_appointment_history(request_id, "patient-b", self.factory), [])


    def test_reschedule_request_notifies_professional_and_records_history(self):
        self.add_consent()
        request_id = self.create()
        respond_request(request_id, "doctor-a", "Accepted", self.factory)
        request_reschedule(
            request_id, "patient-a", date.today() + timedelta(days=6),
            "Evening", self.factory,
        )
        notices = list_appointment_notifications("doctor-a", self.factory)
        self.assertTrue(any("reschedule" in n["message"] for n in notices))
        history = list_appointment_history(request_id, "patient-a", self.factory)
        self.assertIn("Reschedule requested", [e["event_type"] for e in history])

    def test_patient_cancellation_notifies_professional_and_is_logged(self):
        self.add_consent()
        request_id = self.create()
        self.assertTrue(cancel_request(
            request_id, "patient-a", "Plans changed", self.factory
        ))
        notices = list_appointment_notifications("doctor-a", self.factory)
        self.assertTrue(any("cancelled" in n["message"] for n in notices))
        history = list_appointment_history(request_id, "patient-a", self.factory)
        self.assertEqual(history[-1]["previous_status"], "Pending")
        self.assertEqual(history[-1]["new_status"], "Cancelled")


    def test_accepted_appointment_cancellation_records_exact_previous_status(self):
        self.add_consent()
        request_id = self.create()
        self.assertTrue(respond_request(request_id, "doctor-a", "Accepted", self.factory))
        self.assertTrue(cancel_request(
            request_id, "patient-a", "Plans changed", self.factory
        ))
        history = list_appointment_history(request_id, "patient-a", self.factory)
        self.assertEqual(history[-1]["event_type"], "Appointment cancelled")
        self.assertEqual(history[-1]["previous_status"], "Accepted")
        self.assertEqual(history[-1]["new_status"], "Cancelled")

    def test_reschedule_approval_and_decline_have_distinct_history_events(self):
        self.add_consent()
        approved_id = self.create()
        declined_id = self.create()
        respond_request(approved_id, "doctor-a", "Accepted", self.factory)
        respond_request(declined_id, "doctor-a", "Accepted", self.factory)
        target = date.today() + timedelta(days=6)
        self.assertTrue(request_reschedule(
            approved_id, "patient-a", target, "Evening", self.factory
        ))
        self.assertTrue(request_reschedule(
            declined_id, "patient-a", target, "Morning", self.factory
        ))
        self.assertTrue(respond_reschedule(approved_id, "doctor-a", True, self.factory))
        self.assertTrue(respond_reschedule(declined_id, "doctor-a", False, self.factory))
        approved_history = list_appointment_history(approved_id, "patient-a", self.factory)
        declined_history = list_appointment_history(declined_id, "patient-a", self.factory)
        self.assertEqual(approved_history[-1]["event_type"], "Reschedule approved")
        self.assertEqual(declined_history[-1]["event_type"], "Reschedule declined")
        self.assertEqual(approved_history[-1]["previous_status"], "Accepted")
        self.assertEqual(approved_history[-1]["new_status"], "Accepted")
        self.assertEqual(declined_history[-1]["previous_status"], "Accepted")
        self.assertEqual(declined_history[-1]["new_status"], "Accepted")

    def test_patient_can_create_with_active_unexpired_scoped_consent(self):
        self.add_consent()
        request_id = self.create()
        self.assertTrue(request_id)
        self.assertEqual(len(_patient_requests("patient-a", self.factory)), 1)

    def test_missing_consent_blocks_creation(self):
        with self.assertRaisesRegex(ValueError, "consent"):
            self.create()

    def test_consent_for_different_purpose_blocks_creation(self):
        self.add_consent(purposes=["recovery_goals"])
        with self.assertRaisesRegex(ValueError, "consent"):
            self.create()

    def test_expired_consent_blocks_creation_even_if_status_active(self):
        self.add_consent(expiry=date.today() - timedelta(days=1))
        with self.assertRaisesRegex(ValueError, "consent"):
            self.create()

    def test_revoked_consent_blocks_creation(self):
        self.add_consent(status="Revoked")
        with self.assertRaisesRegex(ValueError, "consent"):
            self.create()

    def test_unverified_or_inactive_professional_blocks_creation(self):
        self.add_consent()
        conn = self.factory()
        try:
            conn.execute(
                "UPDATE professional_applications SET status='Pending review' WHERE user_id='doctor-a'"
            )
            conn.commit()
        finally:
            conn.close()
        with self.assertRaisesRegex(ValueError, "consent"):
            self.create()

    def test_inactive_professional_account_blocks_creation(self):
        self.add_consent()
        conn = self.factory()
        try:
            conn.execute("UPDATE users SET active=0 WHERE id='doctor-a'")
            conn.commit()
        finally:
            conn.close()
        with self.assertRaisesRegex(ValueError, "consent"):
            self.create()

    def test_professional_response_rechecks_verification_and_consent(self):
        self.add_consent()
        request_id = self.create()
        conn = self.factory()
        try:
            conn.execute(
                "UPDATE professional_applications SET status='Pending review' WHERE user_id='doctor-a'"
            )
            conn.commit()
        finally:
            conn.close()
        with self.assertRaisesRegex(ValueError, "verified"):
            respond_request(request_id, "doctor-a", "Accepted", self.factory)

    def test_inactive_patient_account_blocks_professional_appointment_access(self):
        self.add_consent()
        appointment_day = date.today() + timedelta(days=2)
        request_id = create_request(
            "patient-a", "doctor-a", appointment_day, "Afternoon",
            "No additional note", self.factory
        )
        self.assertTrue(
            respond_request(request_id, "doctor-a", "Accepted", self.factory)
        )
        conn = self.factory()
        try:
            conn.execute("UPDATE users SET active=0 WHERE id='patient-a'")
            conn.commit()
        finally:
            conn.close()

        self.assertEqual(_professional_requests("doctor-a", self.factory), [])
        self.assertEqual(
            list_professional_calendar(
                "doctor-a", appointment_day, appointment_day, self.factory
            ),
            [],
        )
        self.assertEqual(
            list_appointment_history(request_id, "doctor-a", self.factory), []
        )

    def test_professional_cannot_complete_appointment_after_consent_expiry(self):
        self.add_consent()
        request_id = create_request(
            "patient-a", "doctor-a", date.today(), "Afternoon",
            "No additional note", self.factory
        )
        self.assertTrue(
            respond_request(request_id, "doctor-a", "Accepted", self.factory)
        )
        conn = self.factory()
        try:
            conn.execute(
                "UPDATE patient_professional_consents SET expires_on=? WHERE consent_id=?",
                (
                    (date.today() - timedelta(days=1)).isoformat(),
                    "consent-patient-a-doctor-a",
                ),
            )
            conn.commit()
        finally:
            conn.close()

        with self.assertRaisesRegex(ValueError, "consent"):
            mark_request_completed(request_id, "doctor-a", self.factory)

    def test_professional_cannot_complete_appointment_after_consent_revocation(self):
        self.add_consent()
        request_id = create_request(
            "patient-a", "doctor-a", date.today(), "Afternoon",
            "No additional note", self.factory
        )
        self.assertTrue(
            respond_request(request_id, "doctor-a", "Accepted", self.factory)
        )
        conn = self.factory()
        try:
            conn.execute(
                "UPDATE patient_professional_consents SET status='Revoked' WHERE consent_id=?",
                ("consent-patient-a-doctor-a",),
            )
            conn.commit()
        finally:
            conn.close()

        with self.assertRaisesRegex(ValueError, "consent"):
            mark_request_completed(request_id, "doctor-a", self.factory)

    def test_professional_read_paths_are_blocked_after_consent_revocation(self):
        self.add_consent()
        appointment_day = date.today() + timedelta(days=2)
        request_id = create_request(
            "patient-a", "doctor-a", appointment_day, "Afternoon",
            "No additional note", self.factory
        )
        self.assertTrue(
            respond_request(request_id, "doctor-a", "Accepted", self.factory)
        )
        conn = self.factory()
        try:
            conn.execute(
                "UPDATE patient_professional_consents SET status='Revoked' WHERE consent_id=?",
                ("consent-patient-a-doctor-a",),
            )
            conn.commit()
        finally:
            conn.close()

        self.assertEqual(_professional_requests("doctor-a", self.factory), [])
        self.assertEqual(
            list_professional_calendar(
                "doctor-a", appointment_day, appointment_day, self.factory
            ),
            [],
        )
        self.assertEqual(
            list_appointment_history(request_id, "doctor-a", self.factory), []
        )

    def test_professional_response_fails_after_consent_revocation(self):
        self.add_consent()
        request_id = self.create()
        conn = self.factory()
        try:
            conn.execute(
                "UPDATE patient_professional_consents SET status='Revoked' WHERE consent_id=?",
                ("consent-patient-a-doctor-a",),
            )
            conn.commit()
        finally:
            conn.close()
        with self.assertRaisesRegex(ValueError, "consent"):
            respond_request(request_id, "doctor-a", "Accepted", self.factory)

    def test_patient_and_professional_lists_are_account_scoped(self):
        self.add_consent("patient-a", "doctor-a")
        self.add_consent("patient-b", "doctor-b")
        request_a = self.create("patient-a", "doctor-a")
        request_b = self.create("patient-b", "doctor-b")

        self.assertEqual(
            [r["request_id"] for r in _patient_requests("patient-a", self.factory)],
            [request_a],
        )
        self.assertEqual(
            [r["request_id"] for r in _professional_requests("doctor-b", self.factory)],
            [request_b],
        )

    def test_other_patient_cannot_cancel_or_reschedule_request(self):
        self.add_consent()
        request_id = self.create()
        self.assertFalse(cancel_request(
            request_id, "patient-b", "Plans changed", self.factory
        ))
        with self.assertRaisesRegex(ValueError, "accepted appointment"):
            request_reschedule(
                request_id, "patient-b", date.today() + timedelta(days=4),
                "Morning", self.factory,
            )

    def test_only_whitelisted_cancellation_reasons_are_accepted(self):
        self.add_consent()
        request_id = self.create()
        with self.assertRaisesRegex(ValueError, "cancellation reason"):
            cancel_request(request_id, "patient-a", "private medical reason", self.factory)
        self.assertTrue(cancel_request(request_id, "patient-a", "Plans changed", self.factory))

    def test_other_professional_cannot_respond_or_approve_reschedule(self):
        self.add_consent()
        request_id = self.create()
        self.assertFalse(respond_request(
            request_id, "doctor-b", "Accepted", self.factory
        ))
        respond_request(request_id, "doctor-a", "Accepted", self.factory)
        request_reschedule(
            request_id, "patient-a", date.today() + timedelta(days=5),
            "Morning", self.factory,
        )
        self.assertFalse(respond_reschedule(
            request_id, "doctor-b", True, self.factory
        ))

    def test_reschedule_requires_active_consent_and_patient_ownership(self):
        self.add_consent()
        request_id = self.create()
        respond_request(request_id, "doctor-a", "Accepted", self.factory)
        conn = self.factory()
        try:
            conn.execute(
                "UPDATE patient_professional_consents SET status='Revoked' WHERE consent_id=?",
                ("consent-patient-a-doctor-a",),
            )
            conn.commit()
        finally:
            conn.close()
        with self.assertRaisesRegex(ValueError, "consent"):
            request_reschedule(
                request_id, "patient-a", date.today() + timedelta(days=6),
                "Evening", self.factory,
            )

    def test_completed_status_cannot_be_set_before_scheduled_date(self):
        self.add_consent()
        request_id = self.create()
        respond_request(request_id, "doctor-a", "Accepted", self.factory)
        with self.assertRaisesRegex(ValueError, "before its scheduled date"):
            mark_request_completed(request_id, "doctor-a", self.factory)


    def test_unread_notification_count_and_mark_all_are_account_scoped(self):
        conn = self.factory()
        try:
            conn.executemany("""
                INSERT INTO appointment_notifications
                (recipient_user_id, request_id, message)
                VALUES (?, ?, ?)
            """, [
                ("patient-a", "req-a1", "Your request was accepted."),
                ("patient-a", "req-a2", "Your appointment was rescheduled."),
                ("patient-b", "req-b1", "Your request was declined."),
            ])
            conn.commit()
        finally:
            conn.close()

        self.assertEqual(count_unread_appointment_notifications("patient-a", self.factory), 2)
        self.assertEqual(mark_all_appointment_notifications_read("patient-a", self.factory), 2)
        self.assertEqual(count_unread_appointment_notifications("patient-a", self.factory), 0)
        self.assertEqual(count_unread_appointment_notifications("patient-b", self.factory), 1)

    def test_single_notification_read_is_recipient_scoped(self):
        conn = self.factory()
        try:
            cur = conn.execute("""
                INSERT INTO appointment_notifications
                (recipient_user_id, request_id, message)
                VALUES (?, ?, ?)
            """, ("patient-a", "req-a", "Appointment update"))
            notification_id = cur.lastrowid
            conn.commit()
        finally:
            conn.close()

        self.assertFalse(mark_appointment_notification_read(notification_id, "patient-b", self.factory))
        self.assertEqual(count_unread_appointment_notifications("patient-a", self.factory), 1)
        self.assertTrue(mark_appointment_notification_read(notification_id, "patient-a", self.factory))
        self.assertEqual(count_unread_appointment_notifications("patient-a", self.factory), 0)


    def test_notification_history_filters_read_and_unread_for_owner(self):
        conn = self.factory()
        try:
            conn.execute("""
                INSERT INTO appointment_notifications
                (recipient_user_id, request_id, message, read_at)
                VALUES (?, ?, ?, NULL)
            """, ("patient-a", "req-unread", "New appointment update"))
            conn.execute("""
                INSERT INTO appointment_notifications
                (recipient_user_id, request_id, message, read_at)
                VALUES (?, ?, ?, CURRENT_TIMESTAMP)
            """, ("patient-a", "req-read", "Earlier appointment update"))
            conn.execute("""
                INSERT INTO appointment_notifications
                (recipient_user_id, request_id, message, read_at)
                VALUES (?, ?, ?, NULL)
            """, ("patient-b", "req-other", "Private to another account"))
            conn.commit()
        finally:
            conn.close()

        self.assertEqual(
            [row["request_id"] for row in list_appointment_notifications(
                "patient-a", self.factory, status="unread"
            )],
            ["req-unread"],
        )
        self.assertEqual(
            [row["request_id"] for row in list_appointment_notifications(
                "patient-a", self.factory, status="read"
            )],
            ["req-read"],
        )
        self.assertEqual(len(list_appointment_notifications(
            "patient-a", self.factory, status="all"
        )), 2)

    def test_notification_history_rejects_unknown_filter(self):
        with self.assertRaisesRegex(ValueError, "status must be"):
            list_appointment_notifications(
                "patient-a", self.factory, status="archived"
            )


    def test_assigned_verified_professional_can_read_appointment_history(self):
        self.add_consent()
        request_id = self.create()
        self.assertTrue(respond_request(request_id, "doctor-a", "Accepted", self.factory))

        history = list_appointment_history(request_id, "doctor-a", self.factory)
        self.assertEqual(
            [event["event_type"] for event in history],
            ["Request created", "Professional response"],
        )
        self.assertEqual(history[0]["actor"], "Other party")
        self.assertEqual(history[1]["actor"], "You")

    def test_unrelated_professional_cannot_read_appointment_history(self):
        self.add_consent()
        request_id = self.create()
        self.assertEqual(
            list_appointment_history(request_id, "doctor-b", self.factory), []
        )

    def test_suspended_professional_cannot_read_appointment_history(self):
        self.add_consent()
        request_id = self.create()
        conn = self.factory()
        try:
            conn.execute(
                "UPDATE professional_applications SET status='Suspended' WHERE user_id='doctor-a'"
            )
            conn.commit()
        finally:
            conn.close()
        self.assertEqual(
            list_appointment_history(request_id, "doctor-a", self.factory), []
        )


if __name__ == "__main__":
    unittest.main()
