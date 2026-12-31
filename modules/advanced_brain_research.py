"""Advanced brain and behaviour research engine (educational preview).

Curated conceptual circuit maps are learning aids, not patient-specific models.
They do not infer brain function from behavioural tasks or diagnose conditions.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Tuple


@dataclass(frozen=True)
class CircuitModel:
    model_id: str
    name: str
    system: str
    nodes: tuple[str, ...]
    pathways: tuple[tuple[str, str, str], ...]
    function_summary: str
    evidence_scope: str
    limitations: str


CIRCUIT_MODELS = (
    CircuitModel(
        "cstc_direct", "CSTC direct pathway", "Cortico-striato-thalamo-cortical",
        ("Cortex", "Striatum D1", "GPi/SNr", "Thalamus", "Cortex"),
        (("Cortex", "Striatum D1", "glutamatergic excitation"),
         ("Striatum D1", "GPi/SNr", "GABAergic inhibition"),
         ("GPi/SNr", "Thalamus", "tonic inhibition reduced"),
         ("Thalamus", "Cortex", "excitatory thalamocortical output")),
        "A simplified model in which striatal inhibition of GPi/SNr can disinhibit thalamocortical output.",
        "Canonical circuit-level teaching model",
        "Real CSTC circuits include parallel loops, cell diversity, neuromodulation and context-dependent dynamics."
    ),
    CircuitModel(
        "cstc_indirect", "CSTC indirect pathway", "Cortico-striato-pallido-subthalamic",
        ("Cortex", "Striatum D2", "GPe", "STN", "GPi/SNr", "Thalamus", "Cortex"),
        (("Cortex", "Striatum D2", "glutamatergic excitation"),
         ("Striatum D2", "GPe", "GABAergic inhibition"),
         ("GPe", "STN", "inhibition reduced"),
         ("STN", "GPi/SNr", "glutamatergic excitation"),
         ("GPi/SNr", "Thalamus", "increased inhibition"),
         ("Thalamus", "Cortex", "excitatory thalamocortical output")),
        "A simplified route through GPe and STN that can increase basal-ganglia output inhibition of thalamus.",
        "Canonical circuit-level teaching model",
        "Direct/indirect pathway labels are useful abstractions; pathway effects are not a complete account of action selection."
    ),
    CircuitModel(
        "cstc_hyperdirect", "CSTC hyperdirect pathway", "Fast cortico-subthalamic route",
        ("Cortex", "STN", "GPi/SNr", "Thalamus"),
        (("Cortex", "STN", "glutamatergic excitation"),
         ("STN", "GPi/SNr", "glutamatergic excitation"),
         ("GPi/SNr", "Thalamus", "increased inhibition")),
        "A rapid cortical route to subthalamic nucleus and basal-ganglia output structures.",
        "Canonical circuit-level teaching model",
        "Its role depends on task, region and network state; it is not a universal stop switch."
    ),
    CircuitModel(
        "salience", "Salience network", "Large-scale functional network",
        ("Anterior insula", "Dorsal anterior cingulate", "Subcortical partners"),
        (("Anterior insula", "Dorsal anterior cingulate", "functional coordination"),
         ("Dorsal anterior cingulate", "Subcortical partners", "context-dependent interaction")),
        "Often associated with detecting behaviourally relevant events and coordinating network transitions.",
        "Network-level research construct",
        "Nodes and boundaries vary across studies; functional connectivity does not establish causal direction."
    ),
    CircuitModel(
        "default_mode", "Default mode network", "Large-scale functional network",
        ("Medial prefrontal cortex", "Posterior cingulate/precuneus", "Angular gyrus", "Medial temporal regions"),
        (("Medial prefrontal cortex", "Posterior cingulate/precuneus", "functional coupling"),
         ("Posterior cingulate/precuneus", "Angular gyrus", "functional coupling")),
        "Often implicated in internally oriented cognition, autobiographical memory and self-related processing.",
        "Network-level research construct",
        "The network is heterogeneous; activity is not a direct readout of a person's thoughts or consciousness."
    ),
    CircuitModel(
        "executive_control", "Frontoparietal control network", "Large-scale functional network",
        ("Dorsolateral prefrontal cortex", "Posterior parietal cortex", "Other control regions"),
        (("Dorsolateral prefrontal cortex", "Posterior parietal cortex", "task-dependent coordination"),),
        "Associated with flexible goal-directed control and working-memory demands.",
        "Network-level research construct",
        "A task score cannot uniquely identify this network or its activity."
    ),
    CircuitModel(
        "hippocampal_memory", "Hippocampal memory system", "Medial temporal memory circuitry",
        ("Entorhinal cortex", "Dentate gyrus", "CA3", "CA1", "Subiculum"),
        (("Entorhinal cortex", "Dentate gyrus", "perforant-path input"),
         ("Dentate gyrus", "CA3", "mossy-fibre pathway"),
         ("CA3", "CA1", "Schaffer collateral pathway"),
         ("CA1", "Subiculum", "hippocampal output route")),
        "A simplified hippocampal formation circuit involved in aspects of episodic memory and relational processing.",
        "Anatomical teaching model",
        "Hippocampal memory relies on wider cortical and subcortical systems; this diagram is not exhaustive."
    ),
    CircuitModel(
        "reward", "Reward and motivation network", "Distributed cortico-striatal-midbrain system",
        ("VTA", "Ventral striatum", "Orbitofrontal cortex", "Medial prefrontal cortex", "Amygdala"),
        (("VTA", "Ventral striatum", "dopaminergic modulation"),
         ("Ventral striatum", "Orbitofrontal cortex", "distributed interaction"),
         ("Amygdala", "Ventral striatum", "distributed interaction"),
         ("Medial prefrontal cortex", "Ventral striatum", "top-down/contextual interaction")),
        "Distributed circuitry contributes to reward learning, valuation, motivation and action selection.",
        "Distributed systems-level teaching model",
        "Dopamine is not simply a pleasure chemical; reward processes involve multiple signals and systems."
    ),
)


def validate_circuit_model(model: CircuitModel) -> list[str]:
    if not isinstance(model, CircuitModel):
        raise TypeError("model must be a CircuitModel")
    errors = []
    for field in ("model_id", "name", "system", "function_summary", "evidence_scope", "limitations"):
        if not isinstance(getattr(model, field), str) or not getattr(model, field).strip():
            errors.append(f"{field} is required")
    if not model.nodes or any(not isinstance(n, str) or not n.strip() for n in model.nodes):
        errors.append("nodes must contain non-empty labels")
    if not model.pathways:
        errors.append("at least one pathway is required")
    node_set = set(model.nodes)
    for pathway in model.pathways:
        if len(pathway) != 3 or pathway[0] not in node_set or pathway[1] not in node_set:
            errors.append("each pathway must connect two declared nodes and include a relation")
            break
        if not pathway[2].strip():
            errors.append("pathway relation is required")
            break
    return errors


def get_circuit_model(model_id: str) -> CircuitModel | None:
    return next((m for m in CIRCUIT_MODELS if m.model_id == model_id), None)


def search_circuit_models(query: str = "", system: str = "") -> list[CircuitModel]:
    query = query.strip().casefold()
    system = system.strip().casefold()
    return [
        model for model in CIRCUIT_MODELS
        if (not system or system in model.system.casefold())
        and (not query or query in " ".join((
            model.name, model.system, model.function_summary,
            " ".join(model.nodes), model.evidence_scope
        )).casefold())
    ]


def pathway_edges(model: CircuitModel) -> tuple[tuple[str, str, str], ...]:
    if validate_circuit_model(model):
        raise ValueError("invalid circuit model")
    return model.pathways


def render_advanced_brain_research(st):
    st.title("🧠 Advanced Brain & Behaviour Research Engine")
    st.caption("Brain World · circuit models, systems neuroscience and research interpretation")
    st.warning(
        "Conceptual educational preview. These models are not live brain scans, "
        "patient-specific measurements, diagnostic tools or proof of causal activity."
    )
    st.subheader("Explore neural systems")
    selected = st.selectbox(
        "Select a circuit or network",
        options=[m.model_id for m in CIRCUIT_MODELS],
        format_func=lambda key: get_circuit_model(key).name,
    )
    model = get_circuit_model(selected)
    st.markdown(f"### {model.name}")
    st.caption(model.system)
    st.write(model.function_summary)
    st.markdown("**Simplified pathway sequence**")
    for source, target, relation in pathway_edges(model):
        st.markdown(f"- **{source}** → **{target}** · {relation}")
    st.markdown("**Model scope**")
    st.write(model.evidence_scope)
    st.markdown("**Limitations**")
    st.write(model.limitations)
    st.subheader("Research interpretation framework")
    st.markdown(
        "- **Anatomy:** identify regions, subdivisions and known connections.\n"
        "- **Physiology:** distinguish excitation, inhibition, modulation and measurement method.\n"
        "- **Network level:** separate structural connectivity, functional connectivity and effective connectivity.\n"
        "- **Behaviour:** treat task performance as an outcome, not a direct measurement of a specific circuit.\n"
        "- **Subjective experience:** distinguish first-person report from neural explanation; do not claim a circuit explains consciousness by itself."
    )
    st.info(
        "All pathway diagrams are simplified literature-based teaching abstractions. "
        "A publication-grade model needs traceable primary sources, species/region specificity, "
        "methods, uncertainty and independent review."
    )
