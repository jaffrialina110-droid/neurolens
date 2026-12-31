"""Global Research Workspace and Publication Studio preview.

No real manuscripts, datasets, or participant records are stored by this module.
The preview models project artefacts and workflow readiness only.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Tuple


WORKSPACE_STAGES = {
    "idea", "literature_review", "research_gap", "question",
    "protocol", "data_collection", "analysis", "manuscript",
    "review", "published",
}
ARTEFACT_TYPES = {
    "literature_review", "research_gap", "research_question",
    "hypothesis", "protocol", "analysis_plan", "manuscript",
}
ARTEFACT_STATUSES = {"draft", "in_review", "approved", "archived"}


@dataclass(frozen=True)
class ResearchArtefact:
    artefact_id: str
    project_id: str
    title: str
    artefact_type: str
    owner_display_name: str
    version: int = 1
    status: str = "draft"
    contributor_names: Tuple[str, ...] = ()
    content_location: str = ""
    demo_record: bool = True


@dataclass(frozen=True)
class ResearchGovernance:
    project_id: str
    human_participant_research: bool
    ethics_status: str
    data_access_approved: bool
    consent_model_defined: bool
    data_management_plan: bool
    protocol_version: str


def validate_artefact(item: ResearchArtefact) -> list[str]:
    if not isinstance(item, ResearchArtefact):
        raise TypeError("item must be a ResearchArtefact")
    errors = []
    for field in ("artefact_id", "project_id", "title", "owner_display_name"):
        value = getattr(item, field)
        if not isinstance(value, str) or not value.strip():
            errors.append(f"{field} is required")
    if item.artefact_type not in ARTEFACT_TYPES:
        errors.append("artefact type is not recognized")
    if item.status not in ARTEFACT_STATUSES:
        errors.append("artefact status is not recognized")
    if type(item.version) is not int or item.version < 1:
        errors.append("version must be a positive integer")
    if not isinstance(item.contributor_names, tuple) or any(
        not isinstance(name, str) or not name.strip()
        for name in item.contributor_names
    ):
        errors.append("contributors must be a tuple of non-empty display names")
    if item.content_location:
        errors.append("external content locations are not accepted in this preview")
    if type(item.demo_record) is not bool:
        errors.append("demo_record must be boolean")
    return errors


def governance_blockers(governance: ResearchGovernance) -> list[str]:
    if not isinstance(governance, ResearchGovernance):
        raise TypeError("governance must be a ResearchGovernance")
    blockers = []
    if governance.human_participant_research:
        if governance.ethics_status != "approved":
            blockers.append("applicable ethics approval is not confirmed")
        if not governance.consent_model_defined:
            blockers.append("participant consent model is not defined")
        if not governance.data_management_plan:
            blockers.append("data management plan is missing")
        if not governance.protocol_version.strip():
            blockers.append("approved protocol version is missing")
    if governance.data_access_approved is not True:
        blockers.append("separate data-access approval is missing")
    return blockers


def publication_readiness(
    artefacts: list[ResearchArtefact], required_types: tuple[str, ...]
) -> dict:
    valid = [item for item in artefacts if not validate_artefact(item)]
    approved_types = {
        item.artefact_type for item in valid if item.status == "approved"
    }
    missing = [kind for kind in required_types if kind not in approved_types]
    return {
        "ready_for_internal_review": not missing,
        "approved_artefact_types": sorted(approved_types),
        "missing_approved_artefacts": missing,
        "publication_claimed": False,
    }


def render_research_workspace(st):
    st.title("📚 Global Research Workspace & Publication Studio")
    st.caption("Research World · collaborative research workflow preview")
    st.warning(
        "Preview only: sample records are fictional. Do not upload participant data, "
        "confidential manuscripts, identifiable records or sensitive datasets."
    )
    st.subheader("Research workflow")
    stages = [
        "Idea", "Literature review", "Research gap", "Question & hypothesis",
        "Protocol", "Data collection", "Analysis", "Manuscript", "Peer review",
    ]
    st.write(" → ".join(stages))
    st.subheader("Workspace artefacts")
    st.write(
        "Create a structured record for literature reviews, research gaps, "
        "questions, hypotheses, protocols, analysis plans and manuscripts."
    )
    demo = [
        ResearchArtefact(
            "DEMO-A1", "DEMO-R-01", "Cognition literature map",
            "literature_review", "Demo Research Lead", status="approved",
            demo_record=True
        ),
        ResearchArtefact(
            "DEMO-A2", "DEMO-R-01", "Decision-making research gap",
            "research_gap", "Demo Research Lead", status="in_review",
            demo_record=True
        ),
        ResearchArtefact(
            "DEMO-A3", "DEMO-R-01", "Proposed research question",
            "research_question", "Demo Research Lead", status="draft",
            demo_record=True
        ),
    ]
    for item in demo:
        st.markdown(f"**{item.title}**")
        st.caption(
            f"{item.artefact_type.replace('_', ' ').title()} · "
            f"v{item.version} · {item.status.replace('_', ' ').title()}"
        )
    st.subheader("Publication readiness checklist")
    readiness = publication_readiness(
        demo, ("literature_review", "research_gap", "research_question", "protocol", "analysis_plan")
    )
    st.write("Approved artefact types: " + (
        ", ".join(readiness["approved_artefact_types"]) or "None"
    ))
    st.write("Still required: " + ", ".join(readiness["missing_approved_artefacts"]))
    st.info("The readiness indicator is an internal checklist, not a quality judgement or publication guarantee.")
    st.subheader("Governance gates")
    st.markdown(
        "- Ethics review and participant consent must be established before applicable recruitment or data collection.\n"
        "- Data access is separately approved and limited by role, purpose and minimum necessity.\n"
        "- Record protocol versions, analysis decisions, provenance and changes.\n"
        "- Contributor roles and authorship expectations must be agreed transparently; the platform does not assign authorship.\n"
        "- Peer review is independent; a workflow status does not certify scientific validity.\n"
        "- De-identified data can still carry re-identification risk and requires governance."
    )
