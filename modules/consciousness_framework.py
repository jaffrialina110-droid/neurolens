"""Consciousness and awareness research framework (educational preview).

This module organizes theories, concepts and methods. It does not determine
whether a person or AI is conscious, nor infer subjective experience from data.
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Theory:
    theory_id: str
    name: str
    central_idea: str
    research_predictions: tuple[str, ...]
    open_questions: tuple[str, ...]
    caution: str


THEORIES = (
    Theory(
        "gnw", "Global Neuronal Workspace",
        "A candidate account in which information becomes globally available to multiple cognitive systems through broad recurrent broadcasting.",
        ("Late, distributed neural activity may accompany reportable access in some paradigms.",
         "Perturbing workspace-related processing may alter flexible access and report."),
        ("Which neural events are necessary rather than merely correlated?",
         "How do task demands and report requirements shape observed signatures?"),
        "Global availability and reportability are not identical to phenomenal experience."
    ),
    Theory(
        "recurrent_processing", "Recurrent Processing Theory",
        "Emphasizes recurrent interactions within and between sensory cortical areas as important for perceptual experience.",
        ("Recurrent sensory interactions may be more informative than early feedforward responses for some perceptual contrasts.",
         "Masking and temporal perturbation can test proposed recurrent contributions."),
        ("Which recurrent patterns are sufficient for experience?",
         "How do recurrent accounts relate to attention and report?"),
        "The theory's predictions and scope are debated; no single signal is a consciousness detector."
    ),
    Theory(
        "higher_order", "Higher-Order Theories",
        "Explore whether a mental state becomes conscious when represented by an appropriate higher-order state.",
        ("Metacognitive access and confidence may provide relevant but indirect evidence.",
         "Dissociations between first-order performance and metacognitive sensitivity can constrain models."),
        ("What kind of higher-order representation is required?",
         "Can experience occur without accurate metacognitive report?"),
        "Metacognitive performance is not a direct measurement of subjective experience."
    ),
    Theory(
        "predictive_processing", "Predictive Processing / Predictive Coding",
        "Frames perception as inference involving predictions and prediction-error signalling across hierarchical systems.",
        ("Context, expectation and sensory evidence can be manipulated to test perceptual inference.",
         "Neural responses may vary with precision-weighted prediction errors."),
        ("How does predictive processing explain phenomenal character?",
         "Which predictions distinguish it from competing accounts?"),
        "Predictive processing is a broad framework, not by itself a complete theory of consciousness."
    ),
    Theory(
        "iit", "Integrated Information Theory",
        "Attempts to relate consciousness to the intrinsic cause-effect structure and integration of a physical system.",
        ("Formal measures and theoretical constraints can be compared across candidate systems.",
         "Predictions may differ from workspace and recurrent-processing approaches."),
        ("How can proposed quantities be estimated for real systems?",
         "How can competing predictions be tested empirically?"),
        "Its assumptions, formalization and empirical interpretation remain contested."
    ),
)


@dataclass(frozen=True)
class ResearchMethod:
    method_id: str
    name: str
    what_it_measures: str
    strengths: str
    limitations: str


METHODS = (
    ResearchMethod("eeg", "EEG / ERP", "Scalp electrical potentials and time-resolved event-related responses.",
                   "High temporal resolution; useful for tracking dynamics.", "Limited spatial localization; signals are indirect and analysis-dependent."),
    ResearchMethod("meg", "MEG", "Magnetic fields associated with neural electrical activity.",
                   "High temporal resolution and useful source modelling.", "Costly, sensitive to environment and source reconstruction assumptions."),
    ResearchMethod("fmri", "fMRI", "Blood-oxygen-level-dependent haemodynamic changes.",
                   "Useful spatial coverage for network-level associations.", "Indirect and slower than neural events; correlation does not establish necessity."),
    ResearchMethod("perturbation", "Perturbational approaches", "Responses to controlled stimulation or perturbation.",
                   "Can help test causal contributions when carefully designed.", "Safety, specificity and interpretation constraints; not a standalone consciousness verdict."),
    ResearchMethod("behavioural_report", "Behavioural and subjective report", "Task performance, confidence and first-person reports.",
                   "Provides access to reportable experience and metacognitive behaviour.", "Reports can be incomplete, biased or unavailable; report is not the whole phenomenon."),
)


def get_theory(theory_id: str) -> Theory | None:
    return next((item for item in THEORIES if item.theory_id == theory_id), None)


def search_theories(query: str = "") -> list[Theory]:
    q = query.strip().casefold()
    if not q:
        return list(THEORIES)
    return [item for item in THEORIES if q in " ".join(
        (item.name, item.central_idea, " ".join(item.research_predictions), " ".join(item.open_questions))
    ).casefold()]


def get_method(method_id: str) -> ResearchMethod | None:
    return next((item for item in METHODS if item.method_id == method_id), None)


def validate_theory(theory: Theory) -> list[str]:
    if not isinstance(theory, Theory):
        raise TypeError("theory must be a Theory")
    errors = []
    for field in ("theory_id", "name", "central_idea", "caution"):
        if not isinstance(getattr(theory, field), str) or not getattr(theory, field).strip():
            errors.append(f"{field} is required")
    if not theory.research_predictions:
        errors.append("at least one research prediction is required")
    if not theory.open_questions:
        errors.append("at least one open question is required")
    return errors


def interpretation_guardrails() -> tuple[str, ...]:
    return (
        "Separate wakefulness, awareness, attention, access, report and metacognition.",
        "Distinguish neural correlates from necessary or sufficient mechanisms.",
        "Treat subjective reports as evidence with limitations, not perfect readouts.",
        "Do not infer consciousness or its absence from a single behavioural or neural measure.",
        "Do not infer subjective experience in an AI system from fluent language or benchmark performance.",
        "State competing theories, methods, uncertainty and alternative explanations."
    )


def render_consciousness_framework(st):
    st.title("🧠 Consciousness & Awareness Research Framework")
    st.caption("Advanced Stage · theories, neural correlates and measurement methods")
    st.warning(
        "Research and education preview only. NeuroLens does not detect, diagnose or certify "
        "consciousness in humans or AI systems."
    )
    st.subheader("Major theoretical frameworks")
    selected_id = st.selectbox(
        "Choose a theory",
        [item.theory_id for item in THEORIES],
        format_func=lambda key: get_theory(key).name,
    )
    theory = get_theory(selected_id)
    st.markdown(f"### {theory.name}")
    st.write(theory.central_idea)
    st.markdown("**Research predictions / questions**")
    for prediction in theory.research_predictions:
        st.markdown(f"- {prediction}")
    st.markdown("**Open scientific questions**")
    for question in theory.open_questions:
        st.markdown(f"- {question}")
    st.caption(f"Interpretive caution: {theory.caution}")
    st.divider()
    st.subheader("Research methods")
    method_id = st.selectbox(
        "Choose a method",
        [item.method_id for item in METHODS],
        format_func=lambda key: get_method(key).name,
    )
    method = get_method(method_id)
    st.write(f"**What it measures:** {method.what_it_measures}")
    st.write(f"**Strength:** {method.strengths}")
    st.write(f"**Limitations:** {method.limitations}")
    st.divider()
    st.subheader("Interpretation guardrails")
    for rule in interpretation_guardrails():
        st.markdown(f"- {rule}")
    st.info(
        "A publication-grade review should compare original studies, operational definitions, "
        "paradigms, sample characteristics, preregistration, analysis choices and replication."
    )
