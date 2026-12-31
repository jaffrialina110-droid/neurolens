"""Emotion, stress and behavioural regulation research preview.

Educational framework only; no emotion detection, diagnosis or physiological
measurement is performed by this module.
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class ResearchModel:
    model_id: str
    name: str
    description: str
    components: tuple[str, ...]
    research_questions: tuple[str, ...]
    limitations: str


MODELS = (
    ResearchModel(
        "appraisal", "Cognitive appraisal and emotion",
        "Emotion is studied in relation to how events are appraised in context, including goals, relevance and coping resources.",
        ("Situation", "Appraisal", "Emotion response", "Reappraisal / action"),
        ("How do appraisals differ across people and contexts?",
         "When does reappraisal alter reported emotion or behaviour?"),
        "Appraisal is not a single fixed sequence; bodily, social and contextual processes interact."
    ),
    ResearchModel(
        "stress_hpa", "Stress response and HPA axis",
        "A multi-system stress response includes hypothalamic, pituitary and adrenal signalling alongside autonomic and immune processes.",
        ("Stress-related appraisal", "Hypothalamus", "Pituitary", "Adrenal cortex", "Feedback regulation"),
        ("How do acute and chronic stress contexts differ?",
         "How do sleep, context and individual differences shape stress responses?"),
        "A self-reported stress score does not measure cortisol or HPA-axis activity."
    ),
    ResearchModel(
        "prefrontal_limbic", "Prefrontal-limbic interactions",
        "Prefrontal, amygdala, hippocampal and other systems interact in context-dependent emotion and action regulation.",
        ("Prefrontal regions", "Amygdala", "Hippocampal system", "Insula / cingulate regions"),
        ("How does context alter coordination among these systems?",
         "What are the limits of inferring regulation from regional activation?"),
        "There is no single 'emotion centre' or simple top-down control pathway."
    ),
    ResearchModel(
        "autonomic", "Autonomic regulation",
        "Sympathetic and parasympathetic processes contribute to bodily state regulation and adapt to context.",
        ("Sympathetic processes", "Parasympathetic processes", "Cardiorespiratory state", "Context"),
        ("How do autonomic measures relate to subjective reports?",
         "How do activity, medication, illness and environment affect signals?"),
        "Heart rate or HRV alone cannot identify a specific emotion or mental state."
    ),
    ResearchModel(
        "motivation", "Motivation and behavioural control",
        "Motivated behaviour reflects interactions among goals, reward learning, effort, context and control systems.",
        ("Goals and values", "Reward learning", "Effort allocation", "Action selection", "Feedback"),
        ("How do reward expectations affect effort and choice?",
         "When do habits and goal-directed control diverge?"),
        "Observed choices are context-sensitive and should not be treated as stable personality labels."
    ),
)


@dataclass(frozen=True)
class RegulationStrategy:
    strategy_id: str
    name: str
    description: str
    research_note: str
    boundary: str


STRATEGIES = (
    RegulationStrategy(
        "reappraisal", "Cognitive reappraisal",
        "Explore alternative interpretations of a situation without denying facts or safety concerns.",
        "Research often studies changes in reported emotion and task-related responses.",
        "Not appropriate as a substitute for addressing an unsafe situation."
    ),
    RegulationStrategy(
        "grounding", "Grounding and attention orientation",
        "Gently orient attention to immediate sensory details and the present environment.",
        "Can be studied as an attention and coping practice; effects vary by person and context.",
        "Stop if it increases distress; this is not treatment or crisis support."
    ),
    RegulationStrategy(
        "paced_breathing", "Comfortable paced breathing",
        "If comfortable, slow and steady breathing may support short-term settling.",
        "Breathing protocols vary; studies differ in duration, pace and outcome measures.",
        "Do not force deep or prolonged breathing; stop if dizzy or uncomfortable."
    ),
    RegulationStrategy(
        "problem_solving", "Structured problem solving",
        "Define a controllable problem, identify options, choose a small next step and review the result.",
        "Can be studied through coping, executive function and behavioural outcomes.",
        "Seek qualified support when problems involve safety, severe distress or impairment."
    ),
    RegulationStrategy(
        "social_support", "Supportive connection",
        "Consider reaching out to a trusted person or appropriate professional.",
        "Social support is associated with coping and wellbeing, with effects shaped by context.",
        "Choose a safe, trusted contact; support needs are individual."
    ),
)


def get_model(model_id: str) -> ResearchModel | None:
    return next((item for item in MODELS if item.model_id == model_id), None)


def search_models(query: str = "") -> list[ResearchModel]:
    q = query.strip().casefold()
    if not q:
        return list(MODELS)
    return [item for item in MODELS if q in " ".join(
        (item.name, item.description, " ".join(item.components), " ".join(item.research_questions))
    ).casefold()]


def get_strategy(strategy_id: str) -> RegulationStrategy | None:
    return next((item for item in STRATEGIES if item.strategy_id == strategy_id), None)


def validate_model(model: ResearchModel) -> list[str]:
    if not isinstance(model, ResearchModel):
        raise TypeError("model must be a ResearchModel")
    errors = []
    for field in ("model_id", "name", "description", "limitations"):
        if not isinstance(getattr(model, field), str) or not getattr(model, field).strip():
            errors.append(f"{field} is required")
    if len(model.components) < 2:
        errors.append("at least two components are required")
    if not model.research_questions:
        errors.append("at least one research question is required")
    return errors


def measurement_distinctions() -> tuple[str, ...]:
    return (
        "Self-report describes a person's reported experience; it is not a physiological measurement.",
        "Physiological signals such as heart rate or cortisol require validated instruments and protocols.",
        "Behavioural observations describe actions in a defined context; they do not reveal a unique emotional cause.",
        "Neural measures are indirect and method-dependent; they do not decode private thoughts or emotions with certainty.",
        "Screening and educational reflection are not clinical diagnosis."
    )


def render_emotion_stress_engine(st):
    st.title("💠 Emotion, Stress & Behaviour Regulation Engine")
    st.caption("Advanced Stage · emotion science, stress systems and regulation research")
    st.warning(
        "Educational research preview only. NeuroLens does not detect emotions, "
        "measure hormones or autonomic activity, or diagnose mental-health conditions."
    )
    st.subheader("Explore research models")
    model_id = st.selectbox(
        "Choose a model",
        [item.model_id for item in MODELS],
        format_func=lambda key: get_model(key).name,
    )
    model = get_model(model_id)
    st.markdown(f"### {model.name}")
    st.write(model.description)
    st.markdown("**Components / systems**")
    for component in model.components:
        st.markdown(f"- {component}")
    st.markdown("**Research questions**")
    for question in model.research_questions:
        st.markdown(f"- {question}")
    st.caption(f"Limitations: {model.limitations}")
    st.divider()
    st.subheader("Regulation and coping approaches")
    strategy_id = st.selectbox(
        "Choose an approach",
        [item.strategy_id for item in STRATEGIES],
        format_func=lambda key: get_strategy(key).name,
    )
    strategy = get_strategy(strategy_id)
    st.write(strategy.description)
    st.caption(f"Research note: {strategy.research_note}")
    st.caption(f"Boundary: {strategy.boundary}")
    st.divider()
    st.subheader("Measurement distinctions")
    for item in measurement_distinctions():
        st.markdown(f"- {item}")
