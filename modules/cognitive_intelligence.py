"""Cognitive and behavioural intelligence framework preview.

This module organizes task observations and self-reports as distinct data types.
It does not diagnose, infer mental states, or measure brain activity.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Tuple


DOMAINS = {
    "attention", "memory", "decision_making", "learning",
    "cognitive_flexibility", "emotion_self_report", "behaviour_self_report",
}
DATA_TYPES = {"task_observation", "self_report", "research_measure"}
VISIBILITY = {"private", "research_opt_in", "public_aggregate"}


@dataclass(frozen=True)
class CognitiveObservation:
    observation_id: str
    domain: str
    data_type: str
    instrument_name: str
    recorded_at: str
    score: float | None = None
    score_unit: str = ""
    context: str = ""
    visibility: str = "private"
    consent_for_research: bool = False
    demo_record: bool = False


def validate_observation(item: CognitiveObservation) -> list[str]:
    if not isinstance(item, CognitiveObservation):
        raise TypeError("item must be a CognitiveObservation")
    errors = []
    for field in ("observation_id", "instrument_name", "recorded_at"):
        value = getattr(item, field)
        if not isinstance(value, str) or not value.strip():
            errors.append(f"{field} is required")
    if item.domain not in DOMAINS:
        errors.append("domain is not recognized")
    if item.data_type not in DATA_TYPES:
        errors.append("data_type is not recognized")
    if item.visibility not in VISIBILITY:
        errors.append("visibility is not recognized")
    if item.score is not None and (type(item.score) not in (int, float) or not 0 <= item.score <= 100):
        errors.append("score must be between 0 and 100 or omitted")
    if item.data_type == "self_report" and item.domain in {"attention", "memory", "decision_making", "learning", "cognitive_flexibility"}:
        errors.append("cognitive self-report must use an explicitly self-reported domain")
    if item.visibility == "research_opt_in" and item.consent_for_research is not True:
        errors.append("explicit research consent is required")
    if item.visibility == "public_aggregate" and item.consent_for_research is not True:
        errors.append("aggregate publication requires explicit research consent")
    if item.demo_record and item.visibility != "private":
        errors.append("demo records must remain private")
    return errors


def research_eligible_observations(items: list[CognitiveObservation]) -> list[CognitiveObservation]:
    return [
        item for item in items
        if not validate_observation(item)
        and item.consent_for_research is True
        and item.visibility in {"research_opt_in", "public_aggregate"}
        and item.demo_record is False
    ]


def summarize_by_domain(items: list[CognitiveObservation]) -> dict:
    """Summarize only counts by domain; never blend self-report with task scores."""
    summary = {}
    for item in items:
        if validate_observation(item):
            continue
        bucket = summary.setdefault(item.domain, {
            "task_observation_count": 0,
            "self_report_count": 0,
            "research_measure_count": 0,
        })
        bucket[f"{item.data_type}_count"] += 1
    return summary


def compare_observation_types(items: list[CognitiveObservation]) -> dict:
    """Return separate score lists; no cross-type composite or diagnosis."""
    output = {"task_observation": [], "self_report": [], "research_measure": []}
    for item in items:
        if validate_observation(item) or item.score is None:
            continue
        output[item.data_type].append({
            "domain": item.domain,
            "score": item.score,
            "unit": item.score_unit,
            "instrument": item.instrument_name,
        })
    return output


def render_cognitive_intelligence(st):
    st.title("🧠 Cognitive & Behavioural Intelligence Network")
    st.caption("Brain World · cognition, behaviour and learning observations")
    st.warning(
        "Educational/research preview only. These exercises and self-reports are not "
        "clinical assessments, diagnoses, validated biomarkers or direct brain measurements."
    )
    demo = [
        CognitiveObservation(
            "DEMO-C1", "attention", "task_observation", "Demo attention task",
            "2026-12-31", score=78, score_unit="percent correct",
            context="Fictional demonstration result", demo_record=True
        ),
        CognitiveObservation(
            "DEMO-C2", "emotion_self_report", "self_report", "Demo reflection scale",
            "2026-12-31", score=62, score_unit="self-rating / 100",
            context="Fictional self-report", demo_record=True
        ),
        CognitiveObservation(
            "DEMO-C3", "memory", "task_observation", "Demo memory sequence",
            "2026-12-31", score=5, score_unit="items recalled",
            context="Fictional demonstration result", demo_record=True
        ),
    ]
    st.subheader("Cognitive domains")
    st.write("Attention · Memory · Decision-making · Learning · Cognitive flexibility")
    st.subheader("Separate observation streams")
    st.markdown(
        "- **Task observations:** performance on a defined task, with task rules and context.\n"
        "- **Self-reports:** a person's own ratings or reflections.\n"
        "- **Research measures:** only measures with documented instruments, methods and permissions."
    )
    summary = summarize_by_domain(demo)
    for domain, counts in summary.items():
        st.markdown(f"**{domain.replace('_', ' ').title()}**")
        st.caption(
            f"Task observations: {counts['task_observation_count']} · "
            f"Self-reports: {counts['self_report_count']} · "
            f"Research measures: {counts['research_measure_count']}"
        )
    st.subheader("Demonstration records")
    for item in demo:
        st.write(
            f"{item.instrument_name}: {item.score} {item.score_unit} "
            f"({item.data_type.replace('_', ' ')})"
        )
    st.subheader("Interpretation safeguards")
    st.markdown(
        "- A task result is affected by task design, practice, fatigue, environment and other factors.\n"
        "- Self-report reflects reported experience, not objective cognitive performance.\n"
        "- Scores from different instruments or domains are not directly interchangeable.\n"
        "- No emotion, personality, addiction or mental-health diagnosis is inferred.\n"
        "- Research use requires explicit consent, ethics review where applicable and governed access.\n"
        "- Users control private records; no data is publicly exposed by default."
    )
    st.info("No real user records are stored by this preview. Demo records are fictional.")
