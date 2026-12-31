"""International research collaboration workspace preview.

This module stores no participant data and grants no access to research datasets.
All visible examples are fictional and excluded from live collaboration.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Tuple


PROJECT_STATUSES = {"draft", "open", "paused", "closed"}
ETHICS_STATUSES = {"not_required", "not_started", "pending", "approved", "rejected"}


@dataclass(frozen=True)
class ResearchProject:
    project_id: str
    title: str
    research_domain: str
    summary: str
    methods: Tuple[str, ...]
    countries: Tuple[str, ...]
    roles_needed: Tuple[str, ...]
    status: str = "draft"
    uses_human_participant_data: bool = False
    ethics_status: str = "not_started"
    owner_consent: bool = False
    demo_record: bool = True


@dataclass(frozen=True)
class CollaborationRequest:
    request_id: str
    project_id: str
    applicant_display_name: str
    requested_role: str
    message: str
    applicant_consent: bool
    status: str = "pending"


def validate_project(project: ResearchProject) -> list[str]:
    if not isinstance(project, ResearchProject):
        raise TypeError("project must be a ResearchProject")
    errors = []
    for field in ("project_id", "title", "research_domain", "summary"):
        value = getattr(project, field)
        if not isinstance(value, str) or not value.strip():
            errors.append(f"{field} is required")
    for field in ("methods", "countries", "roles_needed"):
        value = getattr(project, field)
        if not isinstance(value, tuple) or any(
            not isinstance(item, str) or not item.strip() for item in value
        ):
            errors.append(f"{field} must be a tuple of non-empty strings")
    if project.status not in PROJECT_STATUSES:
        errors.append("project status is not recognized")
    if project.ethics_status not in ETHICS_STATUSES:
        errors.append("ethics status is not recognized")
    if type(project.uses_human_participant_data) is not bool:
        errors.append("uses_human_participant_data must be boolean")
    if type(project.owner_consent) is not bool:
        errors.append("owner_consent must be boolean")
    if type(project.demo_record) is not bool:
        errors.append("demo_record must be boolean")
    if project.uses_human_participant_data and project.ethics_status not in {
        "pending", "approved", "rejected"
    }:
        errors.append("human-participant project must record an ethics review state")
    if project.status == "open" and project.uses_human_participant_data and project.ethics_status != "approved":
        errors.append("human-participant project cannot open before ethics approval")
    return errors


def discoverable_projects(projects: list[ResearchProject]) -> list[ResearchProject]:
    return [
        project for project in projects
        if not validate_project(project)
        and project.status == "open"
        and project.owner_consent is True
        and project.demo_record is False
    ]


def search_projects(
    projects: list[ResearchProject],
    *,
    domain: str = "",
    country: str = "",
    role: str = "",
    method: str = "",
) -> list[ResearchProject]:
    domain, country, role, method = (
        item.strip().casefold() for item in (domain, country, role, method)
    )
    def matches(project: ResearchProject) -> bool:
        return (
            (not domain or domain in project.research_domain.casefold())
            and (not country or any(country == item.casefold() for item in project.countries))
            and (not role or any(role in item.casefold() for item in project.roles_needed))
            and (not method or any(method in item.casefold() for item in project.methods))
        )
    return [project for project in discoverable_projects(projects) if matches(project)]


def validate_collaboration_request(
    request: CollaborationRequest, project: ResearchProject
) -> list[str]:
    if not isinstance(request, CollaborationRequest):
        raise TypeError("request must be a CollaborationRequest")
    errors = []
    for field in ("request_id", "project_id", "applicant_display_name", "requested_role"):
        value = getattr(request, field)
        if not isinstance(value, str) or not value.strip():
            errors.append(f"{field} is required")
    if request.project_id != project.project_id:
        errors.append("request project does not match selected project")
    if request.requested_role not in project.roles_needed:
        errors.append("requested role is not listed for this project")
    if request.applicant_consent is not True:
        errors.append("applicant consent is required")
    if request.status not in {"pending", "accepted", "declined", "withdrawn"}:
        errors.append("request status is not recognized")
    return errors


def render_research_collaboration(st):
    st.title("🌐 International Research Collaboration")
    st.caption("Research World · project discovery and team-building preview")
    st.warning(
        "Preview only: examples are fictional, no real collaboration requests are sent, "
        "and no participant-level data or research datasets are stored or shared here."
    )
    demos = [
        ResearchProject(
            "DEMO-R-01", "Cognition and Decision-Making Across Contexts",
            "Cognitive neuroscience", "A proposed literature-led comparison of decision processes.",
            ("Literature review", "Survey design", "Statistical analysis"),
            ("PK", "GB"), ("Literature reviewer", "Data analyst"),
            status="open", owner_consent=True, demo_record=True
        ),
        ResearchProject(
            "DEMO-R-02", "Community Mental Health and Recovery Pathways",
            "Mental health", "A proposed protocol-development collaboration.",
            ("Qualitative methods", "Protocol development"),
            ("PK", "AE"), ("Research coordinator", "Methods reviewer"),
            status="draft", uses_human_participant_data=True,
            ethics_status="pending", owner_consent=True, demo_record=True
        ),
    ]
    st.info("0 real projects are currently open for collaboration.")
    st.subheader("Project discovery")
    domain = st.text_input("Research domain", placeholder="e.g. cognitive neuroscience")
    country = st.text_input("Country code", placeholder="e.g. PK")
    role = st.text_input("Role needed", placeholder="e.g. data analyst")
    method = st.text_input("Method", placeholder="e.g. literature review")
    results = search_projects(demos, domain=domain, country=country, role=role, method=method)
    if not results:
        st.info("No real consented projects are available in this preview.")
    for project in results:
        st.markdown(f"**{project.title}**")
        st.caption(f"{project.research_domain} · Countries: {', '.join(project.countries)}")
        st.write(project.summary)
        st.write("Methods: " + ", ".join(project.methods))
        st.write("Roles: " + ", ".join(project.roles_needed))
    st.subheader("Collaboration governance")
    st.markdown(
        "- Project owners define scope, roles, expected contributions and authorship criteria before work begins.\n"
        "- Participation is opt-in; invitations and requests require explicit consent.\n"
        "- Human-participant research requires applicable ethics/IRB review before recruitment or data collection.\n"
        "- Research consent is separate from clinical care consent.\n"
        "- Identifiable clinical records stay separate from governed, de-identified research datasets.\n"
        "- Dataset access needs separate approval, least-privilege permissions and audit logging.\n"
        "- Record protocol version, approvals, data provenance, analysis decisions and contribution history.\n"
        "- NeuroLens does not certify ethics approval, authorship or scientific validity automatically."
    )
