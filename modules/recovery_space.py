"""Opt-in NeuroLens recovery check-ins.

This module stores only structured, self-reported check-in fields. It deliberately
does not store journal text, diagnosis, substance details, or free-text crisis notes.
"""
from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from datetime import date
from typing import Any, Callable, Iterator

import streamlit as st

from modules.storage import get_connection as get_legacy_connection
from modules.recovery_data_export import build_recovery_data_export


@contextmanager
def _connection(connection_factory: Callable[[], Any] | None = None) -> Iterator[sqlite3.Connection]:
    """Use the host app database when supplied; otherwise use module storage."""
    if connection_factory is None:
        with get_legacy_connection() as conn:
            yield conn
        return
    conn = connection_factory()
    try:
        # SQLite disables foreign-key enforcement per connection by default.
        # Enforce it even for injected/test connection factories.
        conn.execute("PRAGMA foreign_keys = ON")
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


MOOD_OPTIONS = ["Very difficult", "Difficult", "Neutral", "Okay", "Good"]
ENERGY_OPTIONS = ["Very low", "Low", "Moderate", "High", "Very high"]
SUPPORT_OPTIONS = [
    "No additional support right now",
    "I would like coping ideas",
    "I would like to contact a trusted person",
    "I would like professional support",
]


def init_recovery_tables(connection_factory: Callable[[], Any] | None = None) -> None:
    """Create the opt-in recovery tables without changing legacy tables."""
    with _connection(connection_factory) as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS recovery_checkins (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id TEXT NOT NULL,
                checkin_date TEXT NOT NULL,
                mood TEXT NOT NULL,
                energy TEXT NOT NULL,
                craving_level INTEGER,
                sleep_quality TEXT NOT NULL,
                support_preference TEXT NOT NULL,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(user_id, checkin_date),
                FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE
            )
            """
        )
        conn.execute(
            """
            CREATE INDEX IF NOT EXISTS idx_recovery_checkins_user_date
            ON recovery_checkins(user_id, checkin_date DESC)
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS recovery_goals (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id TEXT NOT NULL,
                goal_key TEXT NOT NULL,
                target_date TEXT,
                status TEXT NOT NULL DEFAULT 'Active',
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE
            )
            """
        )
        conn.execute(
            """
            CREATE INDEX IF NOT EXISTS idx_recovery_goals_user_status
            ON recovery_goals(user_id, status, target_date)
            """
        )
        conn.execute(
            """
            CREATE TRIGGER IF NOT EXISTS validate_recovery_checkin_insert
            BEFORE INSERT ON recovery_checkins
            WHEN
                date(NEW.checkin_date) IS NULL
                OR date(NEW.checkin_date, '+0 days') != NEW.checkin_date
                OR NEW.mood NOT IN ('Very difficult', 'Difficult', 'Neutral', 'Okay', 'Good')
                OR NEW.energy NOT IN ('Very low', 'Low', 'Moderate', 'High', 'Very high')
                OR NEW.sleep_quality NOT IN ('Very low', 'Low', 'Moderate', 'High', 'Very high')
                OR NEW.support_preference NOT IN (
                    'No additional support right now',
                    'I would like coping ideas',
                    'I would like to contact a trusted person',
                    'I would like professional support'
                )
                OR (NEW.craving_level IS NOT NULL AND
                    (typeof(NEW.craving_level) != 'integer' OR NEW.craving_level < 0 OR NEW.craving_level > 10))
            BEGIN
                SELECT RAISE(ABORT, 'Invalid recovery check-in values.');
            END
            """
        )
        conn.execute(
            """
            CREATE TRIGGER IF NOT EXISTS validate_recovery_checkin_update
            BEFORE UPDATE ON recovery_checkins
            WHEN
                date(NEW.checkin_date) IS NULL
                OR date(NEW.checkin_date, '+0 days') != NEW.checkin_date
                OR NEW.mood NOT IN ('Very difficult', 'Difficult', 'Neutral', 'Okay', 'Good')
                OR NEW.energy NOT IN ('Very low', 'Low', 'Moderate', 'High', 'Very high')
                OR NEW.sleep_quality NOT IN ('Very low', 'Low', 'Moderate', 'High', 'Very high')
                OR NEW.support_preference NOT IN (
                    'No additional support right now',
                    'I would like coping ideas',
                    'I would like to contact a trusted person',
                    'I would like professional support'
                )
                OR (NEW.craving_level IS NOT NULL AND
                    (typeof(NEW.craving_level) != 'integer' OR NEW.craving_level < 0 OR NEW.craving_level > 10))
            BEGIN
                SELECT RAISE(ABORT, 'Invalid recovery check-in values.');
            END
            """
        )
        conn.execute(
            """
            CREATE TRIGGER IF NOT EXISTS validate_recovery_goal_insert
            BEFORE INSERT ON recovery_goals
            WHEN
                NEW.goal_key NOT IN (
                    'Build a steady daily routine',
                    'Practice one healthy coping activity',
                    'Reach out to a trusted person',
                    'Attend a support appointment',
                    'Improve my sleep routine',
                    'Spend time on a meaningful activity'
                )
                OR NEW.status NOT IN ('Active', 'Completed')
                OR (NEW.target_date IS NOT NULL AND
                    (date(NEW.target_date) IS NULL OR date(NEW.target_date, '+0 days') != NEW.target_date))
            BEGIN
                SELECT RAISE(ABORT, 'Invalid recovery goal values.');
            END
            """
        )
        conn.execute(
            """
            CREATE TRIGGER IF NOT EXISTS validate_recovery_goal_update
            BEFORE UPDATE ON recovery_goals
            WHEN
                NEW.goal_key NOT IN (
                    'Build a steady daily routine',
                    'Practice one healthy coping activity',
                    'Reach out to a trusted person',
                    'Attend a support appointment',
                    'Improve my sleep routine',
                    'Spend time on a meaningful activity'
                )
                OR NEW.status NOT IN ('Active', 'Completed')
                OR (NEW.target_date IS NOT NULL AND
                    (date(NEW.target_date) IS NULL OR date(NEW.target_date, '+0 days') != NEW.target_date))
            BEGIN
                SELECT RAISE(ABORT, 'Invalid recovery goal values.');
            END
            """
        )


def _validated_iso_date(value: Any, field_name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field_name} must be a valid YYYY-MM-DD date.")
    try:
        parsed = date.fromisoformat(value)
    except ValueError as exc:
        raise ValueError(f"{field_name} must be a valid YYYY-MM-DD date.") from exc
    if parsed.isoformat() != value:
        raise ValueError(f"{field_name} must use YYYY-MM-DD format.")
    return value


def save_checkin(
    user_id: str | int,
    checkin_date: str,
    mood: str,
    energy: str,
    craving_level: int | None,
    sleep_quality: str,
    support_preference: str,
    connection_factory: Callable[[], Any] | None = None,
) -> None:
    """Insert or update only the authenticated user's structured check-in."""
    if user_id is None or not str(user_id).strip():
        raise ValueError("A valid signed-in user is required.")
    _validated_iso_date(checkin_date, "Check-in date")
    if mood not in MOOD_OPTIONS:
        raise ValueError("Invalid mood selection.")
    if energy not in ENERGY_OPTIONS:
        raise ValueError("Invalid energy selection.")
    if sleep_quality not in ENERGY_OPTIONS:
        raise ValueError("Invalid sleep selection.")
    if support_preference not in SUPPORT_OPTIONS:
        raise ValueError("Invalid support selection.")
    if craving_level is not None and (
        isinstance(craving_level, bool)
        or not isinstance(craving_level, int)
        or not 0 <= craving_level <= 10
    ):
        raise ValueError("Craving level must be between 0 and 10.")

    with _connection(connection_factory) as conn:
        conn.execute(
            """
            INSERT INTO recovery_checkins
                (user_id, checkin_date, mood, energy, craving_level,
                 sleep_quality, support_preference)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(user_id, checkin_date) DO UPDATE SET
                mood=excluded.mood,
                energy=excluded.energy,
                craving_level=excluded.craving_level,
                sleep_quality=excluded.sleep_quality,
                support_preference=excluded.support_preference,
                updated_at=CURRENT_TIMESTAMP
            """,
            (
                user_id,
                checkin_date,
                mood,
                energy,
                craving_level,
                sleep_quality,
                support_preference,
            ),
        )


def list_checkins(user_id: str | int, limit: int = 30, connection_factory: Callable[[], Any] | None = None) -> list[dict[str, Any]]:
    """Return only the requested user's recent structured check-ins."""
    if user_id is None or not str(user_id).strip():
        raise ValueError("A valid signed-in user is required.")
    safe_limit = max(1, min(int(limit), 90))
    with _connection(connection_factory) as conn:
        rows = conn.execute(
            """
            SELECT checkin_date, mood, energy, craving_level,
                   sleep_quality, support_preference
            FROM recovery_checkins
            WHERE user_id = ?
            ORDER BY checkin_date DESC
            LIMIT ?
            """,
            (user_id, safe_limit),
        ).fetchall()
    return [dict(row) for row in rows]


def list_checkins_for_export(
    user_id: str | int,
    connection_factory: Callable[[], Any] | None = None,
) -> list[dict[str, Any]]:
    """Return export-ready check-ins scoped to one signed-in user."""
    if user_id is None or not str(user_id).strip():
        raise ValueError("A valid signed-in user is required.")
    with _connection(connection_factory) as conn:
        rows = conn.execute(
            """
            SELECT checkin_date, mood, energy, craving_level,
                   sleep_quality, support_preference, created_at, updated_at
            FROM recovery_checkins
            WHERE user_id = ?
            ORDER BY checkin_date DESC
            LIMIT 90
            """,
            (user_id,),
        ).fetchall()
    return [dict(row) for row in rows]


def delete_checkin(user_id: str | int, checkin_date: str, connection_factory: Callable[[], Any] | None = None) -> bool:
    """Delete one date belonging to the signed-in user only."""
    if user_id is None or not str(user_id).strip():
        raise ValueError("A valid signed-in user is required.")
    date.fromisoformat(checkin_date)
    with _connection(connection_factory) as conn:
        cursor = conn.execute(
            "DELETE FROM recovery_checkins WHERE user_id = ? AND checkin_date = ?",
            (user_id, checkin_date),
        )
        return cursor.rowcount == 1




RECOVERY_STORIES = {
    "One small step": {
        "theme": "Starting again",
        "story": (
            "A fictional character named Sara wakes up feeling that yesterday "
            "did not go the way she hoped. She decides that today does not need "
            "a perfect plan. She opens the curtains, drinks some water, and "
            "messages someone she trusts. It is a small beginning, not a complete "
            "solution. By evening, she notices that one manageable step was still "
            "worth taking."
        ),
        "prompt": "What is one small, kind step that feels manageable today?",
        "activity": "Choose one simple action that takes five minutes or less.",
    },
    "A difficult moment": {
        "theme": "Getting through a tough feeling",
        "story": (
            "A fictional character named Hamza notices a difficult feeling "
            "building during a stressful afternoon. Instead of judging himself, "
            "he pauses and moves to a calmer place. He tries slow, comfortable "
            "breathing and contacts a trusted person. The feeling does not vanish "
            "instantly, but he does not have to face the moment alone."
        ),
        "prompt": "Who could you contact when a moment feels difficult?",
        "activity": "Write down one trusted person or professional support option.",
    },
    "Asking for support": {
        "theme": "You do not have to do everything alone",
        "story": (
            "A fictional character named Noor has been trying to manage everything "
            "quietly. One day, she sends a short message: 'I am having a hard day. "
            "Can you listen for a few minutes?' The conversation is not magical, "
            "and it does not solve every problem. But asking for support makes the "
            "next step feel less lonely."
        ),
        "prompt": "What words would make it easier to ask someone for support?",
        "activity": "Prepare a short message you could send to a trusted person.",
    },
}


GOAL_OPTIONS = [
    "Build a steady daily routine",
    "Practice one healthy coping activity",
    "Reach out to a trusted person",
    "Attend a support appointment",
    "Improve my sleep routine",
    "Spend time on a meaningful activity",
]


def create_recovery_goal(
    user_id: str | int,
    goal_key: str,
    target_date: str | None = None,
    connection_factory: Callable[[], Any] | None = None,
) -> int:
    """Create a predefined personal goal owned by the signed-in user."""
    if user_id is None or not str(user_id).strip():
        raise ValueError("A valid signed-in user is required.")
    if goal_key not in GOAL_OPTIONS:
        raise ValueError("Choose a goal from the approved list.")
    if target_date is not None:
        target_date = _validated_iso_date(target_date, "Goal target date")
    with _connection(connection_factory) as conn:
        cursor = conn.execute(
            """
            INSERT INTO recovery_goals (user_id, goal_key, target_date)
            VALUES (?, ?, ?)
            """,
            (user_id, goal_key, target_date),
        )
        return int(cursor.lastrowid)


def list_recovery_goals(
    user_id: str | int,
    connection_factory: Callable[[], Any] | None = None,
) -> list[dict[str, Any]]:
    """List only goals belonging to the requested user."""
    if user_id is None or not str(user_id).strip():
        raise ValueError("A valid signed-in user is required.")
    with _connection(connection_factory) as conn:
        rows = conn.execute(
            """
            SELECT id, goal_key, target_date, status, created_at, updated_at
            FROM recovery_goals
            WHERE user_id = ?
            ORDER BY CASE status WHEN 'Active' THEN 0 ELSE 1 END,
                     COALESCE(target_date, '9999-12-31'), id DESC
            """,
            (user_id,),
        ).fetchall()
    return [dict(row) for row in rows]


def update_recovery_goal_status(
    user_id: str | int,
    goal_id: int,
    status: str,
    connection_factory: Callable[[], Any] | None = None,
) -> bool:
    """Change status only for a goal owned by the signed-in user."""
    if user_id is None or not str(user_id).strip():
        raise ValueError("A valid signed-in user is required.")
    if status not in ("Active", "Completed"):
        raise ValueError("Invalid goal status.")
    with _connection(connection_factory) as conn:
        cursor = conn.execute(
            """
            UPDATE recovery_goals
            SET status = ?, updated_at = CURRENT_TIMESTAMP
            WHERE id = ? AND user_id = ?
            """,
            (status, int(goal_id), user_id),
        )
        return cursor.rowcount == 1


def delete_recovery_goal(
    user_id: str | int,
    goal_id: int,
    connection_factory: Callable[[], Any] | None = None,
) -> bool:
    """Delete only a goal owned by the signed-in user."""
    if user_id is None or not str(user_id).strip():
        raise ValueError("A valid signed-in user is required.")
    with _connection(connection_factory) as conn:
        cursor = conn.execute(
            "DELETE FROM recovery_goals WHERE id = ? AND user_id = ?",
            (int(goal_id), user_id),
        )
        return cursor.rowcount == 1


def get_weekly_summary(
    user_id: str | int,
    week_start: date,
    connection_factory: Callable[[], Any] | None = None,
) -> dict[str, Any]:
    """Summarize one user's check-ins for a Monday-to-Sunday period."""
    if user_id is None or not str(user_id).strip():
        raise ValueError("A valid signed-in user is required.")
    if type(week_start) is not date:
        raise ValueError("Week start must be a date.")
    if week_start.weekday() != 0:
        raise ValueError("The selected week must start on Monday.")
    week_end = date.fromordinal(week_start.toordinal() + 6)
    with _connection(connection_factory) as conn:
        rows = conn.execute(
            """
            SELECT mood, energy, craving_level, sleep_quality, support_preference
            FROM recovery_checkins
            WHERE user_id = ? AND checkin_date BETWEEN ? AND ?
            ORDER BY checkin_date ASC
            """,
            (user_id, week_start.isoformat(), week_end.isoformat()),
        ).fetchall()
    records = [dict(row) for row in rows]
    craving_values = [
        row["craving_level"] for row in records
        if row["craving_level"] is not None
    ]
    mood_counts: dict[str, int] = {}
    for row in records:
        mood_counts[row["mood"]] = mood_counts.get(row["mood"], 0) + 1
    support_counts: dict[str, int] = {}
    for row in records:
        support_counts[row["support_preference"]] = (
            support_counts.get(row["support_preference"], 0) + 1
        )
    return {
        "week_start": week_start.isoformat(),
        "week_end": week_end.isoformat(),
        "checkin_count": len(records),
        "mood_counts": mood_counts,
        "support_counts": support_counts,
        "average_craving": (
            round(sum(craving_values) / len(craving_values), 1)
            if craving_values else None
        ),
        "craving_entries": len(craving_values),
    }



def get_monthly_summary(
    user_id: str | int,
    year: int,
    month: int,
    connection_factory: Callable[[], Any] | None = None,
) -> dict[str, Any]:
    """Summarize one user's structured check-ins for a calendar month."""
    if user_id is None or not str(user_id).strip():
        raise ValueError("A valid signed-in user is required.")
    if isinstance(year, bool) or not isinstance(year, int) or not 1 <= year <= 9999:
        raise ValueError("Year must be a valid calendar year.")
    if isinstance(month, bool) or not isinstance(month, int) or not 1 <= month <= 12:
        raise ValueError("Month must be between 1 and 12.")
    month_start = date(year, month, 1)
    if month == 12:
        next_month = date(year + 1, 1, 1)
    else:
        next_month = date(year, month + 1, 1)
    month_end = date.fromordinal(next_month.toordinal() - 1)
    with _connection(connection_factory) as conn:
        rows = conn.execute(
            """
            SELECT mood, energy, craving_level, sleep_quality, support_preference
            FROM recovery_checkins
            WHERE user_id = ? AND checkin_date BETWEEN ? AND ?
            ORDER BY checkin_date ASC
            """,
            (user_id, month_start.isoformat(), month_end.isoformat()),
        ).fetchall()
    records = [dict(row) for row in rows]
    def counts_for(field: str) -> dict[str, int]:
        result: dict[str, int] = {}
        for record in records:
            value = record[field]
            result[value] = result.get(value, 0) + 1
        return result
    craving_values = [
        row["craving_level"] for row in records
        if row["craving_level"] is not None
    ]
    return {
        "month_start": month_start.isoformat(),
        "month_end": month_end.isoformat(),
        "days_in_month": month_end.day,
        "checkin_count": len(records),
        "mood_counts": counts_for("mood"),
        "energy_counts": counts_for("energy"),
        "sleep_counts": counts_for("sleep_quality"),
        "support_counts": counts_for("support_preference"),
        "average_craving": (
            round(sum(craving_values) / len(craving_values), 1)
            if craving_values else None
        ),
        "craving_entries": len(craving_values),
    }


def _render_recovery_space_unchecked(user: dict[str, Any], connection_factory: Callable[[], Any] | None = None) -> None:
    """Render the first opt-in Recovery Space UI for a signed-in account."""
    if not user or not str(user.get("id", "")).strip():
        st.info("Please sign in to open your private Recovery Space.")
        return

    init_recovery_tables(connection_factory)
    user_id = user["id"]

    st.title("My Recovery Space")
    st.caption("A private space for optional, self-reported check-ins.")
    st.info(
        "This is a wellbeing reflection tool, not a medical assessment or "
        "treatment. Your entries are stored separately from the Private Journal "
        "and are not automatically shared with professionals or researchers."
    )

    with st.form("recovery_daily_checkin"):
        st.subheader("Daily check-in")
        checkin_date = st.date_input("Date", value=date.today())
        mood = st.select_slider(
            "How are you feeling?",
            options=MOOD_OPTIONS,
            value="Neutral",
        )
        energy = st.select_slider(
            "How is your energy?",
            options=ENERGY_OPTIONS,
            value="Moderate",
        )
        sleep_quality = st.select_slider(
            "How was your sleep?",
            options=ENERGY_OPTIONS,
            value="Moderate",
        )
        track_craving = st.checkbox(
            "Include an optional craving-intensity check-in"
        )
        craving_level = None
        if track_craving:
            craving_level = st.slider(
                "Craving intensity (self-reported)",
                min_value=0,
                max_value=10,
                value=0,
            )
        support_preference = st.selectbox(
            "What kind of support would help?",
            SUPPORT_OPTIONS,
        )
        submitted = st.form_submit_button(
            "Save private check-in",
            use_container_width=True,
        )

    if submitted:
        try:
            save_checkin(
                user_id=user_id,
                checkin_date=checkin_date.isoformat(),
                mood=mood,
                energy=energy,
                craving_level=craving_level,
                sleep_quality=sleep_quality,
                support_preference=support_preference,
                connection_factory=connection_factory,
            )
            st.success("Your check-in has been saved to your private Recovery Space.")
        except (ValueError, sqlite3.Error):
            st.error("The check-in could not be saved. Please try again.")


    st.divider()
    st.subheader("Weekly reflection")
    selected_week = st.date_input(
        "Choose any date in the week",
        value=date.today(),
        key="recovery_week_picker",
    )
    week_start = date.fromordinal(
        selected_week.toordinal() - selected_week.weekday()
    )
    summary = get_weekly_summary(
        user_id, week_start, connection_factory=connection_factory
    )
    st.caption(
        f"Week: {summary['week_start']} to {summary['week_end']} "
        "(Monday to Sunday)"
    )
    col1, col2 = st.columns(2)
    col1.metric("Check-ins completed", f"{summary['checkin_count']} / 7")
    if summary["average_craving"] is None:
        col2.metric("Average craving rating", "Not recorded")
    else:
        col2.metric(
            "Average craving rating",
            f"{summary['average_craving']} / 10",
        )
    if summary["mood_counts"]:
        st.caption("Mood entries recorded this week")
        st.dataframe(
            [
                {"Mood": mood, "Entries": count}
                for mood, count in summary["mood_counts"].items()
            ],
            use_container_width=True,
            hide_index=True,
        )
    else:
        st.caption("No check-ins recorded for this week yet.")
    if summary["support_counts"]:
        st.caption("Support preferences selected")
        st.dataframe(
            [
                {"Support preference": preference, "Entries": count}
                for preference, count in summary["support_counts"].items()
            ],
            use_container_width=True,
            hide_index=True,
        )
    st.caption(
        "This report describes only your self-reported entries. "
        "It is not a diagnosis, treatment assessment, or measure of clinical recovery."
    )


    st.divider()
    st.subheader("Monthly reflection")
    selected_month = st.date_input(
        "Choose any date in the month",
        value=date.today().replace(day=1),
        key="recovery_month_picker",
    )
    monthly = get_monthly_summary(
        user_id,
        selected_month.year,
        selected_month.month,
        connection_factory=connection_factory,
    )
    st.caption(
        f"Period: {monthly['month_start']} to {monthly['month_end']}"
    )
    month_col1, month_col2 = st.columns(2)
    month_col1.metric(
        "Check-ins this month",
        f"{monthly['checkin_count']} / {monthly['days_in_month']}",
    )
    month_col2.metric(
        "Average craving rating",
        (
            f"{monthly['average_craving']} / 10"
            if monthly["average_craving"] is not None
            else "Not recorded"
        ),
    )
    for section_title, field_name in (
        ("Mood pattern", "mood_counts"),
        ("Energy pattern", "energy_counts"),
        ("Sleep pattern", "sleep_counts"),
    ):
        pattern = monthly[field_name]
        st.caption(section_title)
        if pattern:
            st.dataframe(
                [
                    {"Self-report": label, "Entries": count}
                    for label, count in pattern.items()
                ],
                use_container_width=True,
                hide_index=True,
            )
        else:
            st.caption("No entries recorded for this month.")
    st.caption(
        "Monthly summaries are based only on your own saved check-ins. "
        "They do not diagnose a condition or measure treatment success."
    )


    st.divider()
    st.subheader("My personal goals")
    st.caption(
        "Choose small, realistic steps. Goals are private to your account "
        "and are not automatically shared with professionals or researchers."
    )
    with st.form("recovery_goal_create"):
        goal_choice = st.selectbox("Choose a goal", GOAL_OPTIONS)
        goal_target = st.date_input(
            "Target date (optional)",
            value=None,
            key="recovery_goal_target",
        )
        goal_submitted = st.form_submit_button("Add my goal")
    if goal_submitted:
        try:
            create_recovery_goal(
                user_id,
                goal_choice,
                goal_target.isoformat() if goal_target else None,
                connection_factory=connection_factory,
            )
            st.success("Your personal goal has been added.")
            st.rerun()
        except (ValueError, sqlite3.Error):
            st.error("The goal could not be saved. Please try again.")

    goals = list_recovery_goals(user_id, connection_factory=connection_factory)
    if not goals:
        st.caption("You have not added a goal yet.")
    else:
        for goal in goals:
            goal_label = goal["goal_key"]
            if goal["target_date"]:
                goal_label += f" · Target: {goal['target_date']}"
            st.write(
                f"{'✓' if goal['status'] == 'Completed' else '○'} "
                f"{goal_label} — {goal['status']}"
            )
        goal_lookup = {
            f"{goal['goal_key']} (#{goal['id']})": goal
            for goal in goals
        }
        selected_goal_label = st.selectbox(
            "Select a goal to update",
            list(goal_lookup),
            key="recovery_goal_manage",
        )
        selected_goal = goal_lookup[selected_goal_label]
        action_col1, action_col2 = st.columns(2)
        if selected_goal["status"] == "Active":
            if action_col1.button("Mark completed", key="recovery_goal_complete"):
                if update_recovery_goal_status(
                    user_id, selected_goal["id"], "Completed",
                    connection_factory=connection_factory,
                ):
                    st.success("Goal marked as completed.")
                    st.rerun()
        else:
            if action_col1.button("Reopen goal", key="recovery_goal_reopen"):
                if update_recovery_goal_status(
                    user_id, selected_goal["id"], "Active",
                    connection_factory=connection_factory,
                ):
                    st.success("Goal reopened.")
                    st.rerun()
        if action_col2.button("Delete goal", key="recovery_goal_delete"):
            if delete_recovery_goal(
                user_id, selected_goal["id"],
                connection_factory=connection_factory,
            ):
                st.success("Goal deleted.")
                st.rerun()

    st.caption(
        "Goals are self-directed reminders, not clinical recommendations "
        "or a substitute for professional care."
    )


    st.divider()
    st.subheader("Recovery Story Studio")
    st.caption(
        "Short, relatable fictional stories for reflection. These are not "
        "real patient testimonials, clinical advice, or a substitute for care."
    )
    selected_story_name = st.selectbox(
        "Choose a story",
        list(RECOVERY_STORIES),
        key="recovery_story_choice",
    )
    selected_story = RECOVERY_STORIES[selected_story_name]
    st.markdown(f"**{selected_story['theme']}**")
    st.write(selected_story["story"])
    st.info(f"Try this small activity: {selected_story['activity']}")
    st.markdown(f"**Reflection:** {selected_story['prompt']}")
    st.text_area(
        "Your private reflection (optional; not saved to the Recovery database)",
        key=f"recovery_story_reflection_{selected_story_name}",
        height=100,
        placeholder="Write only what you feel comfortable keeping in this session.",
    )
    st.caption(
        "Reflection text is not submitted to professionals or researchers "
        "and is not saved by this feature. Avoid entering identifying or "
        "highly sensitive details on a shared device."
    )

    st.divider()
    st.subheader("Download your Recovery Space data")
    st.caption(
        "This export contains only your own structured check-ins and goals. "
        "The downloaded JSON is readable and not encrypted; keep it private."
    )
    try:
        export_checkins = list_checkins_for_export(
            user_id, connection_factory=connection_factory
        )
        export_goals = list_recovery_goals(
            user_id, connection_factory=connection_factory
        )
        recovery_export = build_recovery_data_export(export_checkins, export_goals)
        st.download_button(
            "Download my Recovery Space data (JSON)",
            data=recovery_export.encode("utf-8"),
            file_name="neurolens_recovery_space.json",
            mime="application/json",
            key="download_recovery_space_json",
        )
    except (ValueError, sqlite3.Error):
        st.error("Your Recovery Space export could not be prepared. Please try again later.")

    st.divider()
    st.subheader("Your recent check-ins")
    records = list_checkins(user_id, connection_factory=connection_factory)
    if not records:
        st.caption("No check-ins yet. You can start whenever you feel ready.")
        return

    st.dataframe(records, use_container_width=True, hide_index=True)
    delete_date = st.selectbox(
        "Choose a check-in date to delete",
        [row["checkin_date"] for row in records],
    )
    if st.button("Delete selected check-in", type="secondary"):
        if delete_checkin(user_id, delete_date, connection_factory=connection_factory):
            st.success("Selected check-in deleted.")
            st.rerun()
        else:
            st.info("No matching check-in was found.")


    st.divider()
    st.subheader("Ayna Support Companion — early prototype")
    st.caption(
        "This is a guided, rule-based support tool, not a live AI therapist. "
        "It does not diagnose, prescribe, or replace professional care. "
        "Your selection is handled in this session and is not saved here."
    )
    support_topic = st.selectbox(
        "What kind of support would help right now?",
        [
            "I feel overwhelmed",
            "I am having a craving",
            "I feel lonely or unsupported",
            "I need help taking one small step",
            "I may be in immediate danger",
        ],
        key="recovery_support_topic",
    )
    support_guidance = {
        "I feel overwhelmed": (
            "Pause somewhere as safe and comfortable as possible. Try naming "
            "five things you can see, four things you can feel, and three things "
            "you can hear. Then choose one small next step, such as drinking "
            "water or messaging someone you trust."
        ),
        "I am having a craving": (
            "If it feels safe, create a little distance from the trigger and "
            "delay acting while you contact a trusted support person. Move to a "
            "safer place and consider contacting a qualified health professional. "
            "If you may have taken an unsafe substance or feel physically unwell, "
            "seek urgent medical help now."
        ),
        "I feel lonely or unsupported": (
            "You could send a simple message: 'I am having a difficult moment. "
            "Could you stay with me or talk for a little while?' If the first "
            "person is unavailable, try another trusted person or a local "
            "professional support service."
        ),
        "I need help taking one small step": (
            "Choose just one manageable action for the next few minutes: sit "
            "somewhere safe, drink water if appropriate, step away from a "
            "trigger, or contact someone supportive. You do not need to solve "
            "everything at once."
        ),
        "I may be in immediate danger": (
            "Please do not rely on this app for emergency help. Contact your "
            "local emergency service now or go to the nearest emergency "
            "department. If possible, tell a trusted person nearby and ask them "
            "to stay with you. If there may have been an overdose, severe "
            "withdrawal, loss of consciousness, breathing difficulty, or risk "
            "of self-harm, seek emergency medical help immediately."
        ),
    }
    st.info(support_guidance[support_topic])
    st.caption(
        "For urgent danger, overdose symptoms, severe withdrawal, or risk of "
        "self-harm, contact emergency medical services immediately. The app "
        "cannot monitor you or dispatch help."
    )



def render_recovery_space(
    user: dict[str, Any],
    connection_factory: Callable[[], Any] | None = None,
) -> None:
    """Render Recovery Space without exposing raw database exceptions."""
    try:
        _render_recovery_space_unchecked(user, connection_factory)
    except sqlite3.Error:
        st.error("Recovery Space is temporarily unavailable. Please try again later.")
