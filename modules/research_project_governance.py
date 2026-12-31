"""International research project governance and collaboration agreement preview.

Policy helpers only; no electronic signatures, legal advice, IP transfer,
or enforceable contracts are created by this module.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone

AGREEMENT_STATUSES = {"draft", "proposed", "under_review", "accepted", "declined", "withdrawn", "expired"}
CONTRIBUTION_TYPES = {
    "conceptualization", "methodology", "investigation", "data_curation",
    "formal_analysis", "visualization", "writing_original_draft",
    "writing_review_editing", "supervision", "project_administration",
    "funding_acquisition", "software",
}
IP_OPTIONS = {"background_ip_retained", "project_ip_separate_agreement", "open_license_subject_to_approval"}
DISPUTE_STATES = {"none", "discussion", "mediation", "institutional_review", "closed"}
WITHDRAWAL_STATES = {"not_requested", "requested", "approved", "completed", "denied"}


@dataclass(frozen=True)
class CollaborationAgreement:
    agreement_id: str
    project_id: str
    version: int
    owner_researcher_id: str
    invited_researcher_ids: tuple[str, ...]
    responsibilities: tuple[tuple[str, str], ...]
    contribution_types: tuple[str, ...]
    authorship_criteria: str
    ip_option: str
    data_access_boundary: str
    confidentiality_scope: str
    conflict_disclosure_required: bool
    jurisdiction: str
    status: str = "draft"
    created_at_utc: str = ""


@dataclass(frozen=True)
class AgreementDecision:
    agreement_id: str
    researcher_id: str
    agreement_version: int
    decision: str
    decided_at_utc: str
    rationale: str = ""


@dataclass(frozen=True)
class ConflictDeclaration:
    researcher_id: str
    project_id: str
    declared: bool
    description: str
    reviewed_by: str = ""
    review_status: str = "pending"


@dataclass(frozen=True)
class ContributionRecord:
    researcher_id: str
    project_id: str
    contribution_type: str
    description: str
    recorded_at_utc: str
    confirmed_by_researcher: bool = False


@dataclass(frozen=True)
class WithdrawalRequest:
    researcher_id: str
    project_id: str
    reason: str
    status: str = "requested"


def _nonempty(value):
    return isinstance(value, str) and bool(value.strip())


def _aware(value):
    return isinstance(value, datetime) and value.tzinfo is not None and value.utcoffset() is not None


def validate_agreement(agreement: CollaborationAgreement) -> list[str]:
    if not isinstance(agreement, CollaborationAgreement):
        raise TypeError("agreement must be a CollaborationAgreement")
    errors = []
    for field in ("agreement_id", "project_id", "owner_researcher_id",
                  "authorship_criteria", "data_access_boundary",
                  "confidentiality_scope", "jurisdiction"):
        if not _nonempty(getattr(agreement, field)):
            errors.append(f"{field} is required")
    if type(agreement.version) is not int or agreement.version < 1:
        errors.append("version must be a positive integer")
    if not isinstance(agreement.invited_researcher_ids, tuple) or not agreement.invited_researcher_ids:
        errors.append("at least one invited researcher is required")
    elif any(not _nonempty(x) for x in agreement.invited_researcher_ids):
        errors.append("researcher identifiers must be non-empty")
    elif len(set(agreement.invited_researcher_ids)) != len(agreement.invited_researcher_ids):
        errors.append("invited researcher identifiers must be unique")
    if agreement.owner_researcher_id in agreement.invited_researcher_ids:
        errors.append("project owner cannot be duplicated as an invitee")
    if not isinstance(agreement.responsibilities, tuple) or not agreement.responsibilities:
        errors.append("responsibilities are required")
    else:
        for item in agreement.responsibilities:
            if not isinstance(item, tuple) or len(item) != 2 or not all(_nonempty(x) for x in item):
                errors.append("each responsibility must pair a researcher ID with a task")
                break
            if item[0] not in agreement.invited_researcher_ids and item[0] != agreement.owner_researcher_id:
                errors.append("responsibility assigned to a non-member")
                break
    if not isinstance(agreement.contribution_types, tuple) or not agreement.contribution_types:
        errors.append("contribution types are required")
    elif any(x not in CONTRIBUTION_TYPES for x in agreement.contribution_types):
        errors.append("unknown contribution type")
    if agreement.ip_option not in IP_OPTIONS:
        errors.append("IP option is not recognized")
    if type(agreement.conflict_disclosure_required) is not bool:
        errors.append("conflict_disclosure_required must be boolean")
    if agreement.status not in AGREEMENT_STATUSES:
        errors.append("agreement status is not recognized")
    return errors


def propose_agreement(agreement: CollaborationAgreement, *, now: datetime) -> CollaborationAgreement:
    errors = validate_agreement(agreement)
    if errors:
        raise ValueError("; ".join(errors))
    if not _aware(now):
        raise ValueError("proposal time must be timezone-aware")
    if agreement.status not in {"draft", "proposed"}:
        raise ValueError("only draft or proposed agreements can be proposed")
    from dataclasses import replace
    return replace(
        agreement, status="proposed",
        created_at_utc=now.astimezone(timezone.utc).replace(microsecond=0).isoformat(),
    )


def record_agreement_decision(
    agreement: CollaborationAgreement, *, researcher_id: str,
    decision: str, now: datetime, rationale: str = "",
) -> AgreementDecision:
    if validate_agreement(agreement):
        raise ValueError("agreement is invalid")
    if agreement.status not in {"proposed", "under_review"}:
        raise ValueError("agreement is not open for decisions")
    if researcher_id not in agreement.invited_researcher_ids:
        raise ValueError("researcher is not an invited participant")
    if decision not in {"accepted", "declined"}:
        raise ValueError("decision must be accepted or declined")
    if not _aware(now):
        raise ValueError("decision time must be timezone-aware")
    return AgreementDecision(
        agreement_id=agreement.agreement_id,
        researcher_id=researcher_id,
        agreement_version=agreement.version,
        decision=decision,
        decided_at_utc=now.astimezone(timezone.utc).replace(microsecond=0).isoformat(),
        rationale=rationale.strip() if isinstance(rationale, str) else "",
    )


def all_invitees_accepted(agreement: CollaborationAgreement, decisions) -> bool:
    if validate_agreement(agreement) or agreement.status not in {"proposed", "under_review"}:
        return False
    accepted = {
        d.researcher_id for d in decisions
        if isinstance(d, AgreementDecision)
        and d.agreement_id == agreement.agreement_id
        and d.agreement_version == agreement.version
        and d.decision == "accepted"
    }
    return set(agreement.invited_researcher_ids).issubset(accepted)


def validate_conflict_declaration(declaration: ConflictDeclaration) -> list[str]:
    if not isinstance(declaration, ConflictDeclaration):
        raise TypeError("declaration must be a ConflictDeclaration")
    errors = []
    for field in ("researcher_id", "project_id"):
        if not _nonempty(getattr(declaration, field)):
            errors.append(f"{field} is required")
    if type(declaration.declared) is not bool:
        errors.append("declared must be boolean")
    if declaration.declared and not _nonempty(declaration.description):
        errors.append("a declared conflict requires a description")
    if declaration.review_status not in {"pending", "reviewed", "mitigation_required", "closed"}:
        errors.append("review status is not recognized")
    return errors


def validate_contribution(record: ContributionRecord) -> list[str]:
    if not isinstance(record, ContributionRecord):
        raise TypeError("record must be a ContributionRecord")
    errors = []
    if not _nonempty(record.researcher_id) or not _nonempty(record.project_id):
        errors.append("researcher and project identifiers are required")
    if record.contribution_type not in CONTRIBUTION_TYPES:
        errors.append("contribution type is not recognized")
    if not _nonempty(record.description):
        errors.append("contribution description is required")
    if not _nonempty(record.recorded_at_utc):
        errors.append("recorded timestamp is required")
    if type(record.confirmed_by_researcher) is not bool:
        errors.append("confirmation state must be boolean")
    return errors


def validate_withdrawal(request: WithdrawalRequest) -> list[str]:
    if not isinstance(request, WithdrawalRequest):
        raise TypeError("request must be a WithdrawalRequest")
    errors = []
    if not _nonempty(request.researcher_id) or not _nonempty(request.project_id):
        errors.append("researcher and project identifiers are required")
    if not _nonempty(request.reason):
        errors.append("withdrawal reason is required")
    if request.status not in WITHDRAWAL_STATES:
        errors.append("withdrawal status is not recognized")
    return errors


def render_project_governance(st):
    st.title("International Research Project Governance")
    st.caption("Research World · collaboration agreements and contribution transparency")
    st.warning(
        "Governance preview only. This does not create a legally binding contract, "
        "transfer intellectual property, collect signatures or replace institutional review."
    )
    st.subheader("Collaboration agreement checklist")
    st.markdown(
        "- Project scope, objectives, milestones and responsibilities.\n"
        "- Each collaborator's role, expected contribution and time commitment.\n"
        "- Authorship criteria agreed before substantial work begins.\n"
        "- Background intellectual property distinguished from new project outputs.\n"
        "- Data access, confidentiality, permitted use and publication boundaries.\n"
        "- Country-specific law, institutional policy and dispute route."
    )
    st.subheader("Contribution and authorship record")
    st.markdown(
        "Use a versioned contribution log. Contributions inform authorship discussions "
        "but do not automatically determine author order or guarantee authorship."
    )
    st.subheader("Conflict of interest")
    st.markdown(
        "Require each collaborator to declare relevant financial, professional, "
        "personal or institutional interests and document mitigation decisions."
    )
    st.subheader("Cross-country approval")
    st.markdown(
        "Confirm local institutional approvals, ethics requirements, data-transfer "
        "rules and controller/processor responsibilities before collaboration begins."
    )
    st.subheader("Withdrawal and disputes")
    st.markdown(
        "Provide documented withdrawal requests, project handover, data-access review, "
        "authorship/contribution preservation and escalation to institutional processes."
    )
    st.metric("Live signed agreements", 0)
    st.metric("Live cross-border approvals", 0)
    st.info(
        "Production needs jurisdiction-specific legal review, secure e-signature, "
        "institutional governance, auditable version history and controlled access."
    )
