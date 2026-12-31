"""International research ethics and participant-consent policy preview.

This module models governance decisions only. It does not grant real access,
authenticate ethics documents, contact participants, or replace institutional
review, local law, or a secure production consent-management service.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Iterable

APPROVAL_STATUSES = {"pending_review", "approved", "rejected", "expired", "suspended"}
CONSENT_STATUSES = {"given", "withdrawn", "expired"}
ALLOWED_PURPOSES = {
    "primary_study", "secondary_analysis", "international_collaboration",
    "publication", "future_research", "data_sharing",
}


@dataclass(frozen=True)
class EthicsApproval:
    approval_id: str
    project_id: str
    country_code: str
    committee_name: str
    protocol_version: str
    status: str
    verified_by: str
    verified_at_utc: str
    expires_at_utc: str
    institutional_reference: str
    demo_record: bool = False


@dataclass(frozen=True)
class ConsentFormVersion:
    form_id: str
    version: str
    project_id: str
    purposes: tuple[str, ...]
    effective_at_utc: str
    retired_at_utc: str | None = None


@dataclass(frozen=True)
class ParticipantConsent:
    consent_id: str
    participant_code: str
    project_id: str
    form_id: str
    form_version: str
    granted_purposes: tuple[str, ...]
    status: str
    recorded_at_utc: str
    withdrawn_at_utc: str | None = None
    withdrawal_reason: str = ""
    demo_record: bool = False


@dataclass(frozen=True)
class ConsentAuditEvent:
    event_id: str
    consent_id: str
    event_type: str
    actor_id: str
    occurred_at_utc: str
    rationale: str


def _valid_utc(value: str) -> bool:
    if not isinstance(value, str) or not value.strip():
        return False
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError:
        return False
    return parsed.tzinfo is not None and parsed.utcoffset() is not None


def validate_ethics_approval(approval: EthicsApproval) -> list[str]:
    if not isinstance(approval, EthicsApproval):
        raise TypeError("approval must be an EthicsApproval")
    errors = []
    for name in ("approval_id", "project_id", "committee_name", "protocol_version",
                 "verified_by", "institutional_reference"):
        value = getattr(approval, name)
        if not isinstance(value, str) or not value.strip():
            errors.append(f"{name} is required")
    if not isinstance(approval.country_code, str) or len(approval.country_code) != 2 or not approval.country_code.isalpha():
        errors.append("country_code must be a two-letter country code")
    if approval.status not in APPROVAL_STATUSES:
        errors.append("approval status is not recognized")
    if approval.status == "approved":
        if not _valid_utc(approval.verified_at_utc):
            errors.append("approved status requires a timezone-aware verification timestamp")
        if not _valid_utc(approval.expires_at_utc):
            errors.append("approved status requires a timezone-aware expiry timestamp")
        if approval.demo_record:
            errors.append("demo approval cannot be treated as institutional approval")
    return errors


def ethics_approval_is_current(approval: EthicsApproval, *, project_id: str,
                               protocol_version: str, now: datetime) -> bool:
    if validate_ethics_approval(approval):
        return False
    if approval.status != "approved" or approval.demo_record:
        return False
    if approval.project_id != project_id or approval.protocol_version != protocol_version:
        return False
    if not isinstance(now, datetime) or now.tzinfo is None or now.utcoffset() is None:
        return False
    expiry = datetime.fromisoformat(approval.expires_at_utc)
    return now.astimezone(timezone.utc) < expiry.astimezone(timezone.utc)


def validate_consent_form(form: ConsentFormVersion) -> list[str]:
    if not isinstance(form, ConsentFormVersion):
        raise TypeError("form must be a ConsentFormVersion")
    errors = []
    for name in ("form_id", "version", "project_id"):
        if not isinstance(getattr(form, name), str) or not getattr(form, name).strip():
            errors.append(f"{name} is required")
    if not isinstance(form.purposes, tuple) or not form.purposes:
        errors.append("at least one consent purpose is required")
    elif any(p not in ALLOWED_PURPOSES for p in form.purposes):
        errors.append("form contains an unsupported purpose")
    if len(set(form.purposes)) != len(form.purposes):
        errors.append("consent purposes must be unique")
    if not _valid_utc(form.effective_at_utc):
        errors.append("effective_at_utc must include a timezone")
    if form.retired_at_utc is not None and not _valid_utc(form.retired_at_utc):
        errors.append("retired_at_utc must include a timezone")
    return errors


def validate_participant_consent(consent: ParticipantConsent,
                                 form: ConsentFormVersion) -> list[str]:
    if not isinstance(consent, ParticipantConsent):
        raise TypeError("consent must be a ParticipantConsent")
    errors = validate_consent_form(form)
    if errors:
        return ["consent form invalid: " + item for item in errors]
    for name in ("consent_id", "participant_code", "project_id", "form_id", "form_version"):
        if not isinstance(getattr(consent, name), str) or not getattr(consent, name).strip():
            errors.append(f"{name} is required")
    if consent.project_id != form.project_id or consent.form_id != form.form_id or consent.form_version != form.version:
        errors.append("consent must reference the exact project and form version")
    if not isinstance(consent.granted_purposes, tuple) or not consent.granted_purposes:
        errors.append("at least one granted purpose is required")
    elif not set(consent.granted_purposes).issubset(set(form.purposes)):
        errors.append("granted purposes must be included in the signed form")
    if len(set(consent.granted_purposes)) != len(consent.granted_purposes):
        errors.append("granted purposes must be unique")
    if consent.status not in CONSENT_STATUSES:
        errors.append("consent status is not recognized")
    if not _valid_utc(consent.recorded_at_utc):
        errors.append("recorded_at_utc must include a timezone")
    if consent.status == "withdrawn":
        if not _valid_utc(consent.withdrawn_at_utc):
            errors.append("withdrawn consent requires a withdrawal timestamp")
        if not isinstance(consent.withdrawal_reason, str) or not consent.withdrawal_reason.strip():
            errors.append("withdrawal rationale is required")
    return errors


def consent_allows_purpose(consent: ParticipantConsent, form: ConsentFormVersion,
                           *, purpose: str, now: datetime) -> bool:
    if validate_participant_consent(consent, form):
        return False
    if consent.demo_record or consent.status != "given" or purpose not in ALLOWED_PURPOSES:
        return False
    if purpose not in consent.granted_purposes:
        return False
    if form.retired_at_utc is not None:
        retired = datetime.fromisoformat(form.retired_at_utc)
        if now.astimezone(timezone.utc) >= retired.astimezone(timezone.utc):
            return False
    if not isinstance(now, datetime) or now.tzinfo is None or now.utcoffset() is None:
        return False
    return True


def withdraw_consent(consent: ParticipantConsent, *, actor_id: str,
                     occurred_at: datetime, rationale: str) -> tuple[ParticipantConsent, ConsentAuditEvent]:
    if consent.status != "given":
        raise ValueError("only active consent can be withdrawn")
    if not isinstance(actor_id, str) or not actor_id.strip():
        raise ValueError("actor identity is required")
    if not isinstance(occurred_at, datetime) or occurred_at.tzinfo is None or occurred_at.utcoffset() is None:
        raise ValueError("timezone-aware withdrawal time is required")
    if not isinstance(rationale, str) or not rationale.strip():
        raise ValueError("withdrawal rationale is required")
    timestamp = occurred_at.astimezone(timezone.utc).replace(microsecond=0).isoformat()
    updated = ParticipantConsent(
        consent_id=consent.consent_id, participant_code=consent.participant_code,
        project_id=consent.project_id, form_id=consent.form_id,
        form_version=consent.form_version, granted_purposes=consent.granted_purposes,
        status="withdrawn", recorded_at_utc=consent.recorded_at_utc,
        withdrawn_at_utc=timestamp, withdrawal_reason=rationale.strip(),
        demo_record=consent.demo_record,
    )
    event = ConsentAuditEvent(
        event_id=f"withdrawal:{consent.consent_id}:{timestamp}",
        consent_id=consent.consent_id, event_type="consent_withdrawn",
        actor_id=actor_id.strip(), occurred_at_utc=timestamp,
        rationale=rationale.strip(),
    )
    return updated, event


def research_access_allowed(*, consent: ParticipantConsent, form: ConsentFormVersion,
                            purpose: str, approval: EthicsApproval,
                            protocol_version: str, now: datetime) -> bool:
    return (
        consent.project_id == approval.project_id
        and consent_allows_purpose(consent, form, purpose=purpose, now=now)
        and ethics_approval_is_current(
            approval, project_id=consent.project_id,
            protocol_version=protocol_version, now=now,
        )
    )


def render_ethics_consent(st):
    st.title("International Research Ethics & Consent")
    st.caption("Research World · governance and consent policy preview")
    st.warning(
        "Owner-only preview. No participant data or real approval documents are stored. "
        "This does not replace local law, institutional ethics review or participant communication."
    )
    st.subheader("Ethics approval register")
    st.markdown(
        "- Record country/jurisdiction, committee, protocol version and institutional reference.\n"
        "- Require an authorized human reviewer to verify authenticity and approval scope.\n"
        "- Track expiry, suspension, renewal and protocol amendments.\n"
        "- Never infer approval from country alone; requirements vary by institution and study."
    )
    st.subheader("Consent lifecycle")
    st.markdown(
        "- Preserve each consent-form version and its effective/retirement dates.\n"
        "- Record only the purposes explicitly granted by the participant.\n"
        "- Keep primary study, secondary analysis, publication and data sharing permissions distinct.\n"
        "- A withdrawal blocks future use for the withdrawn purposes and triggers access-review workflow."
    )
    st.subheader("Withdrawal and audit")
    st.markdown(
        "- Record withdrawal timestamp, authorized actor and rationale in an append-only audit trail.\n"
        "- Flag linked dataset access for immediate server-side restriction and review.\n"
        "- Follow the approved protocol and applicable law for already-collected data, retention and deletion; "
        "withdrawal does not automatically mean every historical record can be erased."
    )
    st.metric("Live institutional integrations", 0)
    st.metric("Live participant consent records", 0)
    st.info(
        "Production implementation still requires secure identity, immutable storage, "
        "institutional verification, country-specific legal review, participant-facing "
        "consent capture, and server-side enforcement."
    )
