"""Contract tests for educational cognitive challenge result semantics."""

from modules.modules.modules.modules.modules import cognitive_challenges


class SessionState(dict):
    __getattr__ = dict.__getitem__
    __setattr__ = dict.__setitem__


def test_decision_preference_is_not_recorded_as_a_zero_performance_score(monkeypatch):
    state = SessionState(nl_challenge_results=[])
    monkeypatch.setattr(cognitive_challenges.st, "session_state", state)

    cognitive_challenges.save_result(
        "Decision & Reward",
        None,
        "Option A — Rs. 1,000 today",
        result_type="preference_observation",
    )

    result = state.nl_challenge_results[0]
    assert result["score"] is None
    assert result["result_type"] == "preference_observation"
    assert result["details"] == "Option A — Rs. 1,000 today"


def test_scored_tasks_keep_their_performance_result_type(monkeypatch):
    state = SessionState(nl_challenge_results=[])
    monkeypatch.setattr(cognitive_challenges.st, "session_state", state)

    cognitive_challenges.save_result("Attention", 100, "Correct")

    result = state.nl_challenge_results[0]
    assert result["score"] == 100
    assert result["result_type"] == "task_performance"
