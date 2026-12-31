"""Participant privacy, retention and rights-request governance preview.

Pure policy helpers only. No participant content is stored or deleted here.
Production use requires jurisdiction-specific legal review, secure identity
verification, data inventories, and server-side enforcement.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

REQUEST_TYPES = {"access", "export", "correction", "deletion", "restriction"}
REQUEST_STATUSES = {
    "received", "identity_pending", "under_review", "approved",
    "rejected", "on_hold", "completed",
}
DATA_CATEGORIES = {
    "account", "contact", "research_response", "clinical_record",
    "payment_record", "audit_log", "deidentified_research",
}


@dataclass(frozen=True)
class RetentionPolicy:
    policy_id: str
    jurisdiction: str
    data_category: str
    purpose: str
    retention_days: int
    legal_basis: str
    reviewed_by: str
    effective_at_utc: str


@dataclass(frozen=True)
class ParticipantRightsRequest:
    request_id: str
    participant_code: str
    project_id: str
    request_type: str
    requested_scope: tuple[str, ...]
    received_at_utc: str
    identity_verified: bool
    status: str = "received"
    legal_hold: bool = False
    demo_record: bool = False


@dataclass(frozen=True)
class RetentionRecord:
    record_id: str
    participant_code: str
    project_id: str
    data_category: str
    purpose: str
    created_at_utc: str
    policy_id: str
    legal_hold: bool = False
    demo_record: bool = False


@dataclass(frozen=True)
class RightsDecision:
    request_id: str
    reviewer_id: str
    status: str
    approved_scope: tuple[str, ...]
    rationale: str
    decided_at_utc: str


@dataclass(frozen=True)
class PrivacyAuditEvent:
    event_id: str
    request_id: str
    actor_id: str
    event_type: str
    occurred_at_utc: str
    rationale: str


def _aware(value: str) -> bool:
    if not isinstance(value, str) or not value.strip():
        return False
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError:
        return False
    return parsed.tzinfo is not None and parsed.utcoffset() is not None


def validate_retention_policy(policy: RetentionPolicy) -> list[str]:
    if not isinstance(policy, RetentionPolicy):
        raise TypeError("policy must be a RetentionPolicy")
    errors = []
    for field in ("policy_id", "jurisdiction", "purpose", "legal_basis", "reviewed_by"):
        value = getattr(policy, field)
        if not isinstance(value, str) or not value.strip():
            errors.append(f"{field} is required")
    if policy.data_category not in DATA_CATEGORIES:
        errors.append("data category is not recognized")
    if type(policy.retention_days) is not int or not 1 <= policy.retention_days <= 36500:
        errors.append("retention_days must be between 1 and 36500")
    if not _aware(policy.effective_at_utc):
        errors.append("effective_at_utc must include a timezone")
    return errors


def validate_rights_request(request: ParticipantRightsRequest) -> list[str]:
    if not isinstance(request, ParticipantRightsRequest):
        raise TypeError("request must be a ParticipantRightsRequest")
    errors = []
    for field in ("request_id", "participant_code", "project_id"):
        value = getattr(request, field)
        if not isinstance(value, str) or not value.strip():
            errors.append(f"{field} is required")
    if request.request_type not in REQUEST_TYPES:
        errors.append("request type is not recognized")
    if not isinstance(request.requested_scope, tuple) or not request.requested_scope:
        errors.append("requested scope is required")
    elif any(not isinstance(x, str) or not x.strip() for x in request.requested_scope):
        errors.append("requested scope entries must be non-empty strings")
    if len(set(request.requested_scope)) != len(request.requested_scope):
        errors.append("requested scope entries must be unique")
    if not _aware(request.received_at_utc):
        errors.append("received_at_utc must include a timezone")
    for field in ("identity_verified", "legal_hold", "demo_record"):
        if type(getattr(request, field)) is not bool:
            errors.append(f"{field} must be boolean")
    if request.status not in REQUEST_STATUSES:
        errors.append("request status is not recognized")
    return errors


def retention_expiry(record: RetentionRecord, policy: RetentionPolicy) -> datetime:
    if not isinstance(record, RetentionRecord) or not isinstance(policy, RetentionPolicy):
        raise TypeError("record and policy must use their declared types")
    if validate_retention_policy(policy):
        raise ValueError("retention policy is invalid")
    if record.policy_id != policy.policy_id or record.data_category != policy.data_category:
        raise ValueError("record does not match retention policy")
    if not _aware(record.created_at_utc):
        raise ValueError("record creation time must include a timezone")
    created = datetime.fromisoformat(record.created_at_utc).astimezone(timezone.utc)
    return created + timedelta(days=policy.retention_days)


def retention_is_due(record: RetentionRecord, policy: RetentionPolicy, *, now: datetime) -> bool:
    if not isinstance(now, datetime) or now.tzinfo is None or now.utcoffset() is None:
        return False
    if record.legal_hold or record.demo_record:
        return False
    return now.astimezone(timezone.utc) >= retention_expiry(record, policy)


def decide_rights_request(
    request: ParticipantRightsRequest, *, reviewer_id: str, approved_scope: tuple[str, ...],
    rationale: str, now: datetime, retention_records: tuple[RetentionRecord, ...] = (),
) -> tuple[RightsDecision, PrivacyAuditEvent]:
    errors = validate_rights_request(request)
    if errors:
        raise ValueError("; ".join(errors))
    if request.status not in {"received", "under_review"}:
        raise ValueError("only received or under-review requests can be decided")
    if not request.identity_verified:
        raise ValueError("participant identity must be verified before disclosure or action")
    if request.demo_record:
        raise ValueError("demo requests cannot trigger real participant-rights actions")
    if not isinstance(reviewer_id, str) or not reviewer_id.strip():
        raise ValueError("authorized reviewer identity is required")
    if not isinstance(rationale, str) or not rationale.strip():
        raise ValueError("decision rationale is required")
    if not isinstance(approved_scope, tuple) or not set(approved_scope).issubset(set(request.requested_scope)):
        raise ValueError("approved scope must be a subset of requested scope")
    if len(set(approved_scope)) != len(approved_scope):
        raise ValueError("approved scope must be unique")
    if request.request_type == "deletion":
        if request.legal_hold or any(r.legal_hold for r in retention_records):
            raise ValueError("legal hold blocks deletion; escalate for legal review")
    if not isinstance(now, datetime) or now.tzinfo is None or now.utcoffset() is None:
        raise ValueError("timezone-aware decision time is required")
    status = "approved" if approved_scope else "rejected"
    timestamp = now.astimezone(timezone.utc).replace(microsecond=0).isoformat()
    decision = RightsDecision(
        request_id=request.request_id, reviewer_id=reviewer_id.strip(),
        status=status, approved_scope=approved_scope, rationale=rationale.strip(),
        decided_at_utc=timestamp,
    )
    event = PrivacyAuditEvent(
        event_id=f"rights:{request.request_id}:{timestamp}",
        request_id=request.request_id, actor_id=reviewer_id.strip(),
        event_type=f"request_{status}", occurred_at_utc=timestamp,
        rationale=rationale.strip(),
    )
    return decision, event


def deletion_eligibility(
    record: RetentionRecord, policy: RetentionPolicy, *, now: datetime,
    legal_hold_confirmed: bool,
) -> tuple[bool, str]:
    if type(legal_hold_confirmed) is not bool:
        return False, "legal-hold status must be verified"
    if record.legal_hold or legal_hold_confirmed:
        return False, "legal hold prevents deletion"
    if record.demo_record:
        return False, "demo record is not eligible for production deletion"
    if not retention_is_due(record, policy, now=now):
        return False, "retention period has not ended or date is invalid"
    return True, "eligible for authorized deletion review"


def render_privacy_retention(st):
    st.title("Participant Privacy & Data Retention")
    st.caption("Research World · privacy rights and lifecycle governance preview")
    st.warning(
        "Owner-only preview. No real participant records are stored, exported or deleted. "
        "This is not a legal determination or a live data-rights service."
    )
    st.subheader("Participant rights")
    st.markdown(
        "- Support access, export, correction, restriction and deletion request workflows.\n"
        "- Verify identity before disclosing, changing or deleting personal information.\n"
        "- Record request scope, reviewer, rationale, decision and completion evidence.\n"
        "- Keep requests separate from clinical-care decisions and research participation."
    )
    st.subheader("Retention and deletion")
    st.markdown(
        "- Define retention by jurisdiction, data category, purpose and documented legal basis.\n"
        "- Track creation date, policy version, retention expiry and review status.\n"
        "- Check legal holds, statutory duties and approved research protocols before deletion.\n"
        "- Use secure deletion or irreversible de-identification only after authorized review."
    )
    st.subheader("Privacy safeguards")
    st.markdown(
        "- Minimize collection and apply role-based access.\n"
        "- Separate account, payment, clinical and research data stores.\n"
        "- Encrypt data in transit and at rest; log privileged access.\n"
        "- Define breach response, retention exceptions and cross-border transfer review."
    )
    st.metric("Live participant-rights requests", 0)
    st.metric("Automated deletion jobs", 0)
    st.info(
        "Production needs jurisdiction-specific legal review, verified identity, data inventory, "
        "secure storage, retention automation, immutable audit trails and tested deletion controls."
    )
