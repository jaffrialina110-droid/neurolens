"""Neuroplasticity, learning and cognitive adaptation research preview.

Educational framework only. It is not a clinical intervention or a measure of
synaptic change in an individual.
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class PlasticityConcept:
    concept_id: str
    name: str
    description: str
    research_context: str
    limitations: str


CONCEPTS = (
    PlasticityConcept(
        "ltp", "Long-term potentiation (LTP)",
        "A persistent increase in synaptic efficacy following particular patterns of activity.",
        "Studied in synaptic physiology and models of learning and memory.",
        "LTP is not identical to learning itself and cannot be inferred from a person's task score."
    ),
    PlasticityConcept(
        "ltd", "Long-term depression (LTD)",
        "A persistent decrease in synaptic efficacy under particular activity and biochemical conditions.",
        "Relevant to synaptic refinement, adaptation and some forms of memory-related plasticity.",
        "The mechanisms and effects depend on synapse, circuit, developmental stage and protocol."
    ),
    PlasticityConcept(
        "hebbian", "Hebbian plasticity",
        "A family of ideas in which correlated activity can influence connection strength.",
        "Used in theoretical and computational accounts of associative learning.",
        "Real synaptic plasticity is constrained by timing, inhibition, neuromodulators and homeostatic processes."
    ),
    PlasticityConcept(
        "homeostatic", "Homeostatic plasticity",
        "Mechanisms that help stabilize neural activity and network function over time.",
        "Studied in activity regulation and interactions with learning-related plasticity.",
        "Stabilization is multi-scale and does not imply a simple universal set-point."
    ),
    PlasticityConcept(
        "consolidation", "Memory consolidation",
        "Processes through which newly acquired memories become more stable and integrated over time.",
        "Research considers synaptic and systems-level changes, including sleep-related processes.",
        "Consolidation varies by memory type, context and timescale; sleep is not a guaranteed memory enhancer."
    ),
    PlasticityConcept(
        "myelination", "Activity-dependent myelination",
        "Experience and neural activity can interact with oligodendrocytes and myelin-related properties.",
        "Investigated in skill learning, circuit timing and developmental/adult plasticity.",
        "Mechanisms are complex; ordinary skill improvement does not demonstrate myelin change."
    ),
    PlasticityConcept(
        "habit", "Habit learning and action selection",
        "Repeated behaviour can become less dependent on deliberate outcome evaluation and more cue-driven.",
        "Studied across corticostriatal systems and goal-directed versus habitual control.",
        "Habit is not simply a bad behaviour; task, context and individual differences matter."
    ),
)


@dataclass(frozen=True)
class LearningStage:
    stage_id: str
    title: str
    purpose: str
    practice: str
    reflection: str


LEARNING_STAGES = (
    LearningStage("baseline", "Define a baseline", "Clarify the skill and current observable performance.",
                  "Choose one measurable task and record starting performance.", "Note context, familiarity and possible confounds."),
    LearningStage("encoding", "Focused encoding", "Build an accurate initial representation.",
                  "Use short focused sessions, examples and active recall.", "Identify which concepts remain unclear."),
    LearningStage("practice", "Deliberate practice", "Improve a defined component with feedback.",
                  "Practise a small subskill and adjust difficulty gradually.", "Record errors and the feedback used."),
    LearningStage("spacing", "Spaced retrieval", "Revisit material across time rather than relying only on massed repetition.",
                  "Schedule retrieval attempts with increasing intervals where appropriate.", "Compare retention across sessions."),
    LearningStage("transfer", "Transfer and generalization", "Test whether learning applies beyond the training example.",
                  "Use varied examples and a new context.", "Separate near transfer from far transfer."),
    LearningStage("maintenance", "Maintenance and adaptation", "Check whether performance is retained and adapt the plan.",
                  "Re-test after a delay and revise practice based on evidence.", "Avoid interpreting one result as a stable trait.")
)


def get_concept(concept_id: str) -> PlasticityConcept | None:
    return next((item for item in CONCEPTS if item.concept_id == concept_id), None)


def search_concepts(query: str = "") -> list[PlasticityConcept]:
    q = query.strip().casefold()
    if not q:
        return list(CONCEPTS)
    return [item for item in CONCEPTS if q in " ".join(
        (item.name, item.description, item.research_context, item.limitations)
    ).casefold()]


def get_learning_stage(stage_id: str) -> LearningStage | None:
    return next((item for item in LEARNING_STAGES if item.stage_id == stage_id), None)


def validate_learning_stage(stage: LearningStage) -> list[str]:
    if not isinstance(stage, LearningStage):
        raise TypeError("stage must be a LearningStage")
    errors = []
    for field in ("stage_id", "title", "purpose", "practice", "reflection"):
        if not isinstance(getattr(stage, field), str) or not getattr(stage, field).strip():
            errors.append(f"{field} is required")
    return errors


def learning_plan(skill: str) -> tuple[str, ...]:
    if not isinstance(skill, str) or not skill.strip():
        raise ValueError("skill is required")
    return tuple(
        f"{stage.title}: {stage.practice} Reflection: {stage.reflection}"
        for stage in LEARNING_STAGES
    )


def render_neuroplasticity_engine(st):
    st.title("🌱 Neuroplasticity, Learning & Cognitive Adaptation")
    st.caption("Advanced Stage · learning mechanisms and evidence-aware practice design")
    st.warning(
        "Educational research preview. It does not measure synaptic plasticity, "
        "diagnose cognitive conditions or provide a clinical treatment plan."
    )
    st.subheader("Explore plasticity concepts")
    selected = st.selectbox(
        "Choose a concept",
        [item.concept_id for item in CONCEPTS],
        format_func=lambda key: get_concept(key).name,
    )
    concept = get_concept(selected)
    st.markdown(f"### {concept.name}")
    st.write(concept.description)
    st.markdown("**Research context**")
    st.write(concept.research_context)
    st.markdown("**Limitations**")
    st.write(concept.limitations)
    st.divider()
    st.subheader("Evidence-aware learning pathway")
    for stage in LEARNING_STAGES:
        with st.expander(stage.title):
            st.write(f"**Purpose:** {stage.purpose}")
            st.write(f"**Practice:** {stage.practice}")
            st.write(f"**Reflection:** {stage.reflection}")
    st.info(
        "A learning pathway can structure practice and reflection, but improvement "
        "does not reveal a specific neural mechanism. Compare performance across "
        "sessions and account for sleep, motivation, prior knowledge and task familiarity."
    )
