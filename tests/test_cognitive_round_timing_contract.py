"""Regression contracts for timed, three-round cognitive lab tasks."""

from pathlib import Path


APP_SOURCE = (
    Path(__file__).resolve().parents[1] / "app.py"
).read_text(encoding="utf-8")


def _function_body(name, next_name):
    start = APP_SOURCE.index(f"def {name}():")
    end = APP_SOURCE.find(f"\ndef {next_name}(", start + 1)
    return APP_SOURCE[start:end if end != -1 else None]


def test_memory_uses_three_rounds_and_records_response_time():
    body = _function_body("memory_experiment", "attention_experiment")
    assert '"round_count": len(rounds)' in body
    assert '"response_time_ms": response_time_ms' in body
    assert 'st.metric("Response time"' in body
    assert 'memory_answer_{st.session_state.memory_session_id}_' in body
    assert 'st.session_state.memory_session_id = secrets.token_hex(6)' in body


def test_attention_uses_three_rounds_and_resets_answer_widget_per_round():
    body = _function_body("attention_experiment", "stroop_experiment")
    assert '"round_count": len(rounds)' in body
    assert '"response_time_ms": response_time_ms' in body
    assert 'st.metric("Response time"' in body
    assert 'attention_answer_{st.session_state.attention_session_id}_' in body
    assert 'st.session_state.attention_session_id = secrets.token_hex(6)' in body


def test_stroop_uses_three_rounds_and_resets_answer_widget_per_round():
    body = _function_body("stroop_experiment", "decision_experiment")
    assert '"round_count": len(rounds)' in body
    assert '"response_time_ms": response_time_ms' in body
    assert 'st.metric("Response time"' in body
    assert 'stroop_answer_{st.session_state.stroop_session_id}_' in body
    assert 'st.session_state.stroop_session_id = secrets.token_hex(6)' in body
