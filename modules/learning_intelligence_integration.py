"""Learning, intelligence and cognitive-performance integration framework.

Connects learning pathways and cognitive domains without producing a universal
intelligence score or clinical interpretation.
"""
from dataclasses import dataclass

LEARNING_STAGES = (
    ("baseline", "Define a specific learning goal and starting context."),
    ("encoding", "Engage with material using focused, meaningful study."),
    ("practice", "Use deliberate practice with appropriately graded difficulty."),
    ("retrieval", "Use spaced retrieval and feedback to strengthen accessible knowledge."),
    ("transfer", "Test application in new contexts rather than memorized examples."),
    ("maintenance", "Review retention and adapt the plan over time."),
)

COGNITIVE_DOMAINS = {
    "attention": ("Selective focus", "Sustained attention", "Orienting"),
    "memory": ("Working memory", "Episodic memory", "Semantic memory", "Procedural memory"),
    "executive_function": ("Inhibition", "Cognitive flexibility", "Planning", "Updating"),
    "learning": ("Encoding", "Retrieval practice", "Feedback", "Transfer"),
    "decision_making": ("Risk", "Reward", "Delay", "Uncertainty"),
}

EVIDENCE_TYPES = {"task_observation", "self_report", "research_measure"}
EVIDENCE_LABELS = {
    "task_observation": "Observed performance in a defined task",
    "self_report": "Person-reported experience or perception",
    "research_measure": "Measure collected under an approved research protocol",
}

@dataclass(frozen=True)
class LearningPlan:
    goal: str
    domain: str
    stage: str
    strategy: str
    review_interval_days: int = 7

def validate_learning_plan(plan: LearningPlan) -> list[str]:
    errors = []
    if not plan.goal.strip():
        errors.append("A specific learning goal is required.")
    if plan.domain not in COGNITIVE_DOMAINS:
        errors.append("Unknown cognitive domain.")
    if plan.stage not in {stage[0] for stage in LEARNING_STAGES}:
        errors.append("Unknown learning stage.")
    if not plan.strategy.strip():
        errors.append("A learning strategy is required.")
    if not isinstance(plan.review_interval_days, int) or isinstance(plan.review_interval_days, bool) or not 1 <= plan.review_interval_days <= 365:
        errors.append("Review interval must be an integer from 1 to 365 days.")
    return errors

def separate_evidence(records):
    """Return separate evidence streams; never merge into a global score."""
    grouped = {kind: [] for kind in EVIDENCE_TYPES}
    for record in records:
        kind = record.get("evidence_type")
        if kind in grouped:
            grouped[kind].append(record)
    return grouped

def domain_coverage(records):
    """Count documented domains only; this is coverage, not ability."""
    return {
        domain: sum(1 for record in records if record.get("domain") == domain)
        for domain in COGNITIVE_DOMAINS
    }

def render_learning_intelligence_integration(st):
    st.title("Learning, Intelligence & Cognitive Performance")
    st.caption("Integrated learning and research framework • Owner workspace")
    st.warning("This framework organizes learning activities and evidence. It does not measure general intelligence, diagnose conditions, or infer brain activity.")
    st.subheader("Connected cognitive domains")
    for domain, components in COGNITIVE_DOMAINS.items():
        with st.expander(domain.replace("_", " ").title()):
            st.write(" • ".join(components))
    st.subheader("Learning pathway")
    for index, (stage, description) in enumerate(LEARNING_STAGES, start=1):
        st.markdown(f"**{index}. {stage.replace('_', ' ').title()}** — {description}")
    st.subheader("Evidence must remain distinct")
    for kind, label in EVIDENCE_LABELS.items():
        st.markdown(f"- **{kind.replace('_', ' ').title()}:** {label}.")
    st.info("A count of activities or observations represents documented coverage only—not cognitive ability, intelligence, improvement, or clinical status. Compare results only when instruments, conditions and populations are sufficiently comparable.")
