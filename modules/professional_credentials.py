"""Professional credential review workflow for NeuroLens staging.

No identity documents are uploaded or stored by this preview. All sample records
are fictional. A status of verified must only be assigned after an authorized
human reviewer checks evidence through an approved secure process.
"""
from __future__ import annotations

from dataclasses import dataclass


VALID_STATUSES = {
    "draft", "submitted", "in_review", "verified", "rejected", "expired", "suspended"
}
ALLOWED_TRANSITIONS = {
    "draft": {"submitted"},
    "submitted": {"in_review", "rejected"},
    "in_review": {"verified", "rejected"},
    "verified": {"expired", "suspended"},
    "rejected": {"draft"},
    "expired": {"submitted", "suspended"},
    "suspended": {"in_review"},
}


@dataclass(frozen=True)
class CredentialRecord:
    record_id: str
    display_name: str
    country_code: str
    profession: str
    credential_type: str
    issuing_authority: str
    credential_reference: str
    expiry_date: str
    status: str = "submitted"


def validate_credential_record(record: CredentialRecord) -> list[str]:
    """Validate metadata only; never validate authenticity of a credential."""
    if not isinstance(record, CredentialRecord):
        raise TypeError("record must be a CredentialRecord")
    errors = []
    required = {
        "record_id": record.record_id,
        "display_name": record.display_name,
        "country_code": record.country_code,
        "profession": record.profession,
        "credential_type": record.credential_type,
        "issuing_authority": record.issuing_authority,
        "credential_reference": record.credential_reference,
        "expiry_date": record.expiry_date,
    }
    for field, value in required.items():
        if not isinstance(value, str) or not value.strip():
            errors.append(f"{field} is required")
    if isinstance(record.country_code, str) and (
        len(record.country_code) != 2 or not record.country_code.isalpha()
    ):
        errors.append("country_code must be a two-letter code")
    if isinstance(record.status, str) and record.status not in VALID_STATUSES:
        errors.append("status is not recognized")
    if isinstance(record.expiry_date, str) and record.expiry_date:
        parts = record.expiry_date.split("-")
        if len(parts) != 3 or not (
            len(parts[0]) == 4 and len(parts[1]) == 2 and len(parts[2]) == 2
            and all(part.isdigit() for part in parts)
        ):
            errors.append("expiry_date must use YYYY-MM-DD format")
    return errors


def transition_credential_status(current_status: str, next_status: str) -> str:
    """Enforce allowed review-state transitions."""
    if current_status not in VALID_STATUSES or next_status not in VALID_STATUSES:
        raise ValueError("Unknown credential status")
    if next_status not in ALLOWED_TRANSITIONS[current_status]:
        raise ValueError("Credential status transition is not allowed")
    return next_status


def credential_review_decision(
    record: CredentialRecord,
    *,
    identity_checked: bool,
    issuing_authority_checked: bool,
    credential_authenticity_checked: bool,
    jurisdiction_scope_checked: bool,
    expiry_checked: bool,
    reviewer_authorized: bool,
) -> dict:
    """Return a review gate decision; does not change the stored record."""
    errors = validate_credential_record(record)
    checks = {
        "identity check incomplete": identity_checked is True,
        "issuing authority check incomplete": issuing_authority_checked is True,
        "credential authenticity not confirmed": credential_authenticity_checked is True,
        "jurisdiction and scope not confirmed": jurisdiction_scope_checked is True,
        "expiry check incomplete": expiry_checked is True,
        "reviewer is not authorized": reviewer_authorized is True,
    }
    blockers = errors + [reason for reason, passed in checks.items() if not passed]
    approved = not blockers and record.status == "in_review"
    if record.status != "in_review":
        blockers.append("record must be in_review before verification")
    return {
        "can_mark_verified": approved,
        "status": "review_complete_pending_authorized_action" if approved else "blocked",
        "blockers": blockers,
        "authenticity_verified_by_this_function": False,
    }


def render_credential_management(st):
    """Render fictional credential review examples for the platform owner."""
    st.title("🪪 Professional Verification & Credentials")
    st.caption("Owner preview · fictional records · no document uploads")
    st.warning(
        "This is a workflow demonstration, not a real credential-verification service. "
        "Do not enter personal identifiers, licence numbers, identity documents or patient data."
    )
    rows = [
        {"Review ref": "NL-CRED-DEMO-01", "Professional": "Demo Specialist A",
         "Country": "PK", "Profession": "Clinical Psychologist",
         "Credential": "Professional licence", "Status": "in_review",
         "Expiry": "2027-06-30", "Reviewer": "Pending"},
        {"Review ref": "NL-CRED-DEMO-02", "Professional": "Demo Specialist B",
         "Country": "GB", "Profession": "Psychiatrist",
         "Credential": "Medical registration", "Status": "submitted",
         "Expiry": "2028-02-28", "Reviewer": "Not assigned"},
        {"Review ref": "NL-CRED-DEMO-03", "Professional": "Demo Specialist C",
         "Country": "AE", "Profession": "Addiction Counsellor",
         "Credential": "Practice credential", "Status": "expired",
         "Expiry": "2025-11-30", "Reviewer": "Not assigned"},
    ]
    st.subheader("Credential review queue")
    st.dataframe(rows, use_container_width=True, hide_index=True)
    st.subheader("Verification requirements")
    st.markdown(
        "- Confirm professional identity through an approved verification provider.\n"
        "- Confirm issuing authority directly using independently sourced contact details.\n"
        "- Verify credential authenticity, current status and expiry.\n"
        "- Confirm scope of practice and jurisdiction where services will be offered.\n"
        "- Require authorized human review and record reviewer, evidence reference and timestamp.\n"
        "- Re-check credentials periodically and on expiry, complaints or regulatory changes.\n"
        "- Keep raw identity documents outside this app unless a compliant secure provider and retention policy are approved."
    )
    st.metric("Live verified professionals", "0")
    st.metric("Connected credential verification providers", "0")
    st.error(
        "No identity provider, licensing registry, document vault, background check, "
        "or automated credential verification is connected. Demo records are not real professionals."
    )
