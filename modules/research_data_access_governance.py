"""Research dataset access governance policy preview.

Pure policy checks only. This module does not authenticate users, grant real
database permissions, store datasets, or replace institutional ethics review.
Production enforcement must be server-side and independently security-tested.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Optional

ALLOWED_ROLES = {"principal_investigator", "data_manager", "analyst", "auditor"}
REQUEST_STATUSES = {"pending", "approved", "rejected", "revoked", "expired"}
SENSITIVITY_LEVELS = {"aggregate", "deidentified", "identifiable"}
REQUIRED_GOVERNANCE = {"consent_verified", "ethics_approved", "data_management_plan"}


@dataclass(frozen=True)
class DatasetAccessRequest:
    request_id: str
    project_id: str
    dataset_id: str
    requester_id: str
    requested_role: str
    purpose: str
    fields_requested: tuple[str, ...]
    consent_verified: bool
    ethics_approved: bool
    data_management_plan: bool
    status: str = "pending"
    demo_record: bool = True


@dataclass(frozen=True)
class AccessDecision:
    request_id: str
    reviewer_id: str
    approved_fields: tuple[str, ...]
    approved_role: str
    approved_at_utc: str
    expires_at_utc: str
    rationale: str


def validate_access_request(request: DatasetAccessRequest) -> list[str]:
    if not isinstance(request, DatasetAccessRequest):
        raise TypeError("request must be a DatasetAccessRequest")
    errors = []
    for field in ("request_id", "project_id", "dataset_id", "requester_id", "purpose"):
        value = getattr(request, field)
        if not isinstance(value, str) or not value.strip():
            errors.append(f"{field} is required")
    if request.requested_role not in ALLOWED_ROLES:
        errors.append("requested role is not allowed")
    if not isinstance(request.fields_requested, tuple) or not request.fields_requested:
        errors.append("at least one requested field is required")
    elif any(not isinstance(x, str) or not x.strip() for x in request.fields_requested):
        errors.append("requested fields must be non-empty strings")
    if len(set(request.fields_requested)) != len(request.fields_requested):
        errors.append("requested fields must be unique")
    for field in ("consent_verified", "ethics_approved", "data_management_plan", "demo_record"):
        if type(getattr(request, field)) is not bool:
            errors.append(f"{field} must be boolean")
    if request.status not in REQUEST_STATUSES:
        errors.append("request status is not recognized")
    return errors


def governance_blockers(request: DatasetAccessRequest) -> list[str]:
    errors = validate_access_request(request)
    if errors:
        return errors
    blockers = []
    if request.consent_verified is not True:
        blockers.append("participant consent has not been verified")
    if request.ethics_approved is not True:
        blockers.append("applicable ethics approval has not been verified")
    if request.data_management_plan is not True:
        blockers.append("approved data-management plan is missing")
    if request.demo_record is True:
        blockers.append("demo records cannot receive real dataset access")
    return blockers


def decide_access(
    request: DatasetAccessRequest,
    *,
    reviewer_id: str,
    approved_fields: tuple[str, ...],
    rationale: str,
    now: datetime,
    duration_days: int = 30,
) -> AccessDecision:
    blockers = governance_blockers(request)
    if blockers:
        raise ValueError("; ".join(blockers))
    if request.status != "pending":
        raise ValueError("only pending requests can be reviewed")
    if not isinstance(reviewer_id, str) or not reviewer_id.strip():
        raise ValueError("authorized reviewer identity is required")
    if not isinstance(rationale, str) or not rationale.strip():
        raise ValueError("review rationale is required")
    if not isinstance(approved_fields, tuple) or not approved_fields:
        raise ValueError("at least one field must be approved")
    if len(set(approved_fields)) != len(approved_fields):
        raise ValueError("approved fields must be unique")
    if not set(approved_fields).issubset(set(request.fields_requested)):
        raise ValueError("approved fields must be a subset of requested fields")
    if type(duration_days) is not int or not 1 <= duration_days <= 90:
        raise ValueError("access duration must be between 1 and 90 days")
    if not isinstance(now, datetime) or now.tzinfo is None or now.utcoffset() is None:
        raise ValueError("timezone-aware review time is required")
    start = now.astimezone(timezone.utc)
    end = start.replace(microsecond=0) + __import__("datetime").timedelta(days=duration_days)
    return AccessDecision(
        request_id=request.request_id,
        reviewer_id=reviewer_id.strip(),
        approved_fields=approved_fields,
        approved_role=request.requested_role,
        approved_at_utc=start.replace(microsecond=0).isoformat(),
        expires_at_utc=end.isoformat(),
        rationale=rationale.strip(),
    )


def access_is_current(decision: AccessDecision, now: datetime) -> bool:
    if not isinstance(decision, AccessDecision):
        return False
    if not isinstance(now, datetime) or now.tzinfo is None or now.utcoffset() is None:
        return False
    expiry = datetime.fromisoformat(decision.expires_at_utc)
    return now.astimezone(timezone.utc) < expiry


def render_access_governance(st):
    st.title("Research Data Access & Governance Hub")
    st.caption("Research World · controlled-access policy preview")
    st.warning(
        "Owner preview only. No real dataset permissions are granted, no participant data "
        "is stored, and sample requests are fictional."
    )
    st.subheader("Access approval gates")
    for item in (
        "Verify the researcher's identity and project role independently.",
        "Confirm purpose-specific participant consent and applicable ethics approval.",
        "Check the approved data-management plan and data-use agreement.",
        "Approve only the minimum fields required for the stated research purpose.",
        "Set an expiry date and revoke access when the purpose or approval ends.",
        "Record reviewer identity, rationale, decision time and subsequent access events.",
        "Keep clinical records separate from de-identified research datasets.",
    ):
        st.markdown("- " + item)
    st.subheader("Current preview status")
    st.metric("Real dataset access grants", 0)
    st.info(
        "This policy preview is not an authentication or authorization service. "
        "Production access must be enforced by a trusted server/database layer, "
        "with immutable audit records and independent security review."
    )
