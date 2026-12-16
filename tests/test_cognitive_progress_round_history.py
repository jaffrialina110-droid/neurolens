"""Regression contracts for cognitive progress history presentation."""

from pathlib import Path


SOURCE = (
    Path(__file__).resolve().parents[1] / "app.py"
).read_text(encoding="utf-8")


def test_progress_dashboard_reads_saved_round_metadata():
    start = SOURCE.index("def page_progress_dashboard():")
    end = SOURCE.find("\ndef ", start + 1)
    body = SOURCE[start:end]
    assert 'raw_details.get("rounds", [])' in body
    assert '"round_count"' in body
    assert '"average_response_time_ms"' in body


def test_dashboard_round_count_comes_from_validated_history_not_raw_metadata():
    start = SOURCE.index("def page_progress_dashboard():")
    end = SOURCE.find("\\ndef ", start + 1)
    body = SOURCE[start:end]
    assert '"Rounds": len(rounds)' in body
    assert 'normalize_cognitive_rounds(raw_rounds)' in body
    assert 'raw_details.get("round_count")' not in body


def test_progress_dashboard_shows_response_time_and_round_history():
    start = SOURCE.index("def page_progress_dashboard():")
    end = SOURCE.find("\ndef ", start + 1)
    body = SOURCE[start:end]
    assert '"Average task response time"' in body
    assert '"Round-by-round performance"' in body
    assert '"Accuracy (%)"' in body
    assert '"Response time (ms)"' in body
    assert "View individual cognitive task rounds" in body


def test_preference_observations_stay_out_of_task_performance_history():
    start = SOURCE.index("def page_progress_dashboard():")
    end = SOURCE.find("\ndef ", start + 1)
    body = SOURCE[start:end]
    assert 'if not is_preference:' in body
    assert '"Preference reflection (not scored)"' in body

 
 
def test_progress_dashboard_summarizes_task_performance_separately():
    start = SOURCE.index("def page_progress_dashboard():")
    end = SOURCE.find("\ndef ", start + 1)
    body = SOURCE[start:end]
    assert "task_session_data = []" in body
    assert "if not is_preference:" in body
    assert 'groupby("Challenge", as_index=False)' in body
    assert 'Sessions=("Challenge", "size")' in body
    assert '"Average accuracy (%)": ("Score", "mean")' in body
    assert '"Average response time (ms)", "mean"' in body
    assert 'st.markdown("#### Performance by cognitive task")' in body


def test_progress_dashboard_plots_scored_task_history_chronologically():
    start = SOURCE.index("def page_progress_dashboard():")
    end = SOURCE.find("\ndef ", start + 1)
    body = SOURCE[start:end]
    assert 'progress_df["Result"].eq("Task performance")' in body
    assert 'pd.to_datetime(' in body
    assert 'sort_values("Date")' in body
    assert 'st.markdown("#### Cognitive performance over time")' in body
    assert 'task_trend_df.set_index("Date")["Score"]' in body


def test_progress_dashboard_excludes_non_finite_response_times():
    start = SOURCE.index("def page_progress_dashboard():")
    end = SOURCE.find("\ndef ", start + 1)
    body = SOURCE[start:end]
    assert "math.isfinite(float(response_time))" in body
    assert "response_time >= 0" in body


def test_progress_dashboard_excludes_infinite_scores_and_averages():
    start = SOURCE.index("def page_progress_dashboard():")
    end = SOURCE.find("\ndef ", start + 1)
    body = SOURCE[start:end]
    assert body.count('replace([float("inf"), float("-inf")], float("nan"))') >= 3


def test_progress_dashboard_normalizes_invalid_scores_before_classification():
    start = SOURCE.index("def page_progress_dashboard():")
    end = SOURCE.find("\ndef ", start + 1)
    body = SOURCE[start:end]
    assert "isinstance(score, bool)" in body
    assert "except (TypeError, ValueError, OverflowError)" in body
    assert "not math.isfinite(score)" in body
    assert "or score is None" in body
