"""Regression contracts for cognitive progress history presentation."""

from pathlib import Path


SOURCE = (
    Path(__file__).resolve().parents[1] / "app.py"
).read_text(encoding="utf-8")


def dashboard_source():
    """Return only the dashboard function, excluding later app functions."""
    start = SOURCE.index("def page_progress_dashboard():")
    end = SOURCE.find("\ndef ", start + 1)
    return SOURCE[start:] if end == -1 else SOURCE[start:end]


def test_progress_dashboard_reads_saved_round_metadata():
    body = dashboard_source()
    assert 'raw_details.get("rounds", [])' in body
    assert 'raw_details.get("average_response_time_ms")' in body
    assert 'normalize_cognitive_rounds(raw_rounds)' in body


def test_dashboard_round_count_comes_from_validated_history_not_raw_metadata():
    body = dashboard_source()
    assert '"Rounds": len(rounds)' in body
    assert 'normalize_cognitive_rounds(raw_rounds)' in body
    assert 'raw_details.get("round_count")' not in body


def test_progress_dashboard_shows_response_time_and_round_history():
    body = dashboard_source()
    assert '"Average task response time"' in body
    assert '"Round-by-round performance"' in body
    assert '"Accuracy (%)"' in body
    assert '"Response time (ms)"' in body
    assert "View individual cognitive task rounds" in body


def test_preference_observations_stay_out_of_task_performance_history():
    body = dashboard_source()
    assert "if not is_preference:" in body
    assert '"Preference reflection (not scored)"' in body


def test_progress_dashboard_summarizes_task_performance_separately():
    body = dashboard_source()
    assert "task_session_data = []" in body
    assert "if not is_preference:" in body
    assert 'groupby("Challenge", as_index=False)' in body
    assert 'Sessions=("Challenge", "size")' in body
    assert '"Average accuracy (%)": ("Score", "mean")' in body
    assert '"Average response time (ms)", "mean"' in body
    assert 'st.markdown("#### Performance by cognitive task")' in body


def test_progress_dashboard_plots_scored_task_history_chronologically():
    body = dashboard_source()
    assert 'progress_df["Result"].eq("Task performance")' in body
    assert "pd.to_datetime(" in body
    assert 'sort_values("Date")' in body
    assert 'st.markdown("#### Cognitive performance over time")' in body
    assert 'task_trend_df.set_index("Date")["Score"]' in body


def test_progress_dashboard_excludes_non_finite_response_times():
    body = dashboard_source()
    assert "normalize_response_time_ms(" in body


def test_progress_dashboard_excludes_infinite_scores_and_averages():
    body = dashboard_source()
    assert body.count('replace([float("inf"), float("-inf")], float("nan"))') >= 3


def test_progress_dashboard_normalizes_invalid_scores_before_classification():
    body = dashboard_source()
    assert "normalize_cognitive_score(item.get(\"score\"))" in body
    assert "or score is None" in body



def test_failed_authenticated_save_is_preserved_as_pending_session_result():
    start = SOURCE.index("def save_experiment_result(")
    end = SOURCE.find("\ndef ", start + 1)
    body = SOURCE[start:] if end == -1 else SOURCE[start:end]
    assert 'st.session_state.setdefault(' in body
    assert '"pending_challenge_results"' in body
    assert '"save_status": "pending"' in body
    assert 'if saved:' in body


def test_failed_save_normalizes_invalid_score_before_session_fallback():
    start = SOURCE.index("def save_experiment_result(")
    end = SOURCE.find("\\ndef ", start + 1)
    body = SOURCE[start:] if end == -1 else SOURCE[start:end]
    assert '"score": normalize_cognitive_score(score)' in body
    assert '"score": None if score is None else float(score)' not in body


def test_progress_dashboard_includes_only_current_users_pending_results():
    body = dashboard_source()
    assert 'pending_rows = st.session_state.get("pending_challenge_results", [])' in body
    assert 'if pending_item.get("user_id") == user_id:' in body
    assert '"Save status": (' in body
    assert '"Pending — session only"' in body


def test_pending_results_are_not_mislabeled_as_database_saved():
    body = dashboard_source()
    assert '"Saved"' in body
    assert 'item.get("save_status") == "pending"' in body

def test_challenge_result_save_verifies_the_persisted_user_owned_row():
    start = SOURCE.index("def save_challenge_result(")
    end = SOURCE.find("\\ndef ", start + 1)
    body = SOURCE[start:] if end == -1 else SOURCE[start:end]
    assert "stable_result_id = result_id or secrets.token_hex(16)" in body
    assert "INSERT OR IGNORE INTO challenge_results" in body
    assert "if not inserted:" in body
    assert "saved_row = db_fetch_one(" in body
    assert "WHERE id = ? AND user_id = ?" in body
    assert "return bool(saved_row)" in body


def test_challenge_result_save_reuses_stable_id_and_timestamp():
    start = SOURCE.index("def save_challenge_result(")
    end = SOURCE.find("\\ndef ", start + 1)
    body = SOURCE[start:] if end == -1 else SOURCE[start:end]
    assert "stable_created_at = created_at or datetime.now().isoformat()" in body
    assert "stable_result_id," in body
    assert "stable_created_at" in body


def test_pending_result_retry_reuses_id_and_timestamp_and_waits_for_confirmation():
    body = dashboard_source()
    assert "result_id=pending_id" in body
    assert "created_at=pending_item.get(\"created_at\")" in body
    assert "if retry_saved:" in body
    assert "item.get(\"id\") == pending_id" in body
    assert "item.get(\"user_id\") == user_id" in body
    assert "else:" in body
    assert "Could not save this result yet. Please retry later." in body
