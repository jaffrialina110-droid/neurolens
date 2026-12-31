"""Attention, memory and executive-function research learning engine.

Educational and research-planning content only; not a diagnostic instrument.
"""
from dataclasses import dataclass
from typing import Optional

DOMAINS = {
    "attention": "Selective, sustained and divided attention",
    "working_memory": "Short-term maintenance and manipulation",
    "long_term_memory": "Encoding, consolidation and retrieval",
    "inhibition": "Response inhibition and interference control",
    "cognitive_flexibility": "Set shifting and adaptation",
    "planning": "Goal setting, sequencing and monitoring",
    "decision_making": "Choice under risk, delay and uncertainty",
}

MODEL_CATALOGUE = (
    {"name": "Baddeley working-memory model", "focus": "Phonological loop, visuospatial sketchpad, central executive and episodic buffer", "caveat": "A useful theoretical framework; components are not isolated brain modules."},
    {"name": "Atkinson–Shiffrin memory model", "focus": "Sensory memory, short-term store and long-term store", "caveat": "A simplified information-processing model, not a complete account of memory."},
    {"name": "Posner attention networks", "focus": "Alerting, orienting and executive attention", "caveat": "Network functions interact and are not measured by a single task."},
    {"name": "Miyake executive-function framework", "focus": "Updating, shifting and inhibition", "caveat": "Executive functions are separable but correlated; task impurity matters."},
    {"name": "Multiple-memory systems", "focus": "Episodic, semantic, procedural and other memory systems", "caveat": "Categories overlap and depend on task and theoretical framing."},
    {"name": "Dual-process decision frameworks", "focus": "Fast intuitive and slower deliberative processes", "caveat": "Avoid treating two-process labels as fixed, separate brain systems."},
)

TASK_EXAMPLES = {
    "attention": ("Continuous performance task; visual search", "Accuracy, omissions, reaction-time distribution and lapses"),
    "working_memory": ("Digit span; n-back task", "Span or task accuracy, with difficulty and practice effects reported"),
    "long_term_memory": ("Word-list learning and delayed recall", "Learning curve, immediate recall and delayed recall"),
    "inhibition": ("Stroop; stop-signal task", "Interference or stop-signal estimates with task-specific caveats"),
    "cognitive_flexibility": ("Task-switching; Wisconsin Card Sorting Task", "Switch cost, perseverative errors and learning effects"),
    "planning": ("Tower tasks; multistep planning tasks", "Rule adherence, moves, time and strategy; avoid single-score conclusions"),
    "decision_making": ("Delay discounting; probabilistic choice tasks", "Choice patterns under specified reward, risk and delay conditions"),
}

@dataclass(frozen=True)
class CognitiveFunctionObservation:
    domain: str
    observation_type: str
    method: str
    value: float
    unit: str
    visibility: str = "private"
    consent: bool = False
    demo_record: bool = False
    notes: str = ""

def validate_observation(item: CognitiveFunctionObservation) -> list[str]:
    errors = []
    if item.domain not in DOMAINS:
        errors.append("Unknown cognitive domain.")
    if item.observation_type not in {"task_observation", "self_report", "research_measure"}:
        errors.append("Observation type must be task_observation, self_report or research_measure.")
    if not item.method.strip():
        errors.append("Method is required.")
    if not item.unit.strip():
        errors.append("Unit is required.")
    if not isinstance(item.value, (int, float)) or isinstance(item.value, bool):
        errors.append("Value must be numeric.")
    if item.visibility not in {"private", "research_opt_in", "public_aggregate"}:
        errors.append("Invalid visibility.")
    if item.observation_type == "self_report" and item.domain in {"attention", "working_memory", "long_term_memory", "inhibition", "cognitive_flexibility", "planning", "decision_making"} and "self-report" not in item.method.lower():
        errors.append("Self-report records must identify their method as self-report.")
    if item.observation_type == "research_measure" and not item.consent:
        errors.append("Research measures require explicit research consent.")
    if item.visibility in {"research_opt_in", "public_aggregate"} and not item.consent:
        errors.append("Research or aggregate visibility requires explicit consent.")
    if item.demo_record and item.visibility != "private":
        errors.append("Demo records must remain private.")
    return errors

def research_eligible(item: CognitiveFunctionObservation) -> bool:
    return not validate_observation(item) and item.consent and item.visibility in {"research_opt_in", "public_aggregate"} and not item.demo_record

def separate_observation_groups(items):
    """Keep task observations, self-reports and research measures separate."""
    groups = {"task_observation": [], "self_report": [], "research_measure": []}
    for item in items:
        if item.observation_type in groups:
            groups[item.observation_type].append(item)
    return groups

def render_attention_memory_engine(st):
    st.title("Attention, Memory & Executive Function Engine")
    st.caption("Research learning preview • Owner workspace")
    st.warning("Educational/research-planning content only. Tasks and self-reports here do not diagnose conditions or directly measure brain activity.")
    st.subheader("Core cognitive domains")
    for key, description in DOMAINS.items():
        task, outputs = TASK_EXAMPLES[key]
        with st.expander(key.replace("_", " ").title()):
            st.write(description)
            st.write("**Example methods:** " + task)
            st.write("**Possible outputs:** " + outputs)
    st.subheader("Research frameworks")
    for model in MODEL_CATALOGUE:
        with st.expander(model["name"]):
            st.write(model["focus"])
            st.caption(model["caveat"])
    st.subheader("Measurement and interpretation")
    st.markdown("- **Task observation:** performance in a specified task, under specified conditions.")
    st.markdown("- **Self-report:** a person's account of their own experience; not an objective performance score.")
    st.markdown("- **Research measure:** a measure collected under a defined protocol with explicit consent and appropriate ethics approval.")
    st.info("Report task version, instructions, device, language, timing, practice effects, missing data and limitations. Do not combine unlike measures into a universal cognitive score.")
