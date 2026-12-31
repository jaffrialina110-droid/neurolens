"""Researcher identity, role and permission governance preview.

Pure policy helpers only. No accounts are authenticated and no production
permissions are granted. Production enforcement must be server-side.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone

ACCOUNT_STATUSES = {"pending", "active", "suspended", "revoked"}
ROLES = {
    "principal_investigator", "research_manager", "data_manager",
    "analyst", "auditor", "collaborator",
}
SCOPES = {
    "project_read", "protocol_edit", "project_member_manage",
    "dataset_metadata_read", "dataset_deidentified_read",
    "analysis_run", "aggregate_export", "publication_edit", "audit_read",
}
ROLE_SCOPES = {
    "principal_investigator": {
        "project_read", "protocol_edit", "project_member_manage",
        "dataset_metadata_read", "dataset_deidentified_read",
        "analysis_run", "aggregate_export", "publication_edit", "audit_read",
    },
    "research_manager": {
        "project_read", "protocol_edit", "project_member_manage",
        "dataset_metadata_read", "analysis_run", "aggregate_export",
        "publication_edit",
    },
    "data_manager": {
        "project_read", "dataset_metadata_read", "dataset_deidentified_read",
        "audit_read",
    },
    "analyst": {
        "project_read", "dataset_metadata_read", "dataset_deidentified_read",
        "analysis_run",
    },
    "auditor": {"project_read", "dataset_metadata_read", "audit_read"},
    "collaborator": {"project_read", "publication_edit"},
}


@dataclass(frozen=True)
class ResearcherProfile:
    researcher_id: str
    display_name: str
    country_code: str
    affiliation: str
    account_status: str = "pending"
    identity_verified: bool = False
    affiliation_verified: bool = False
    listing_consent: bool = False
    demo_record: bool = False


@dataclass(frozen=True)
class RoleAssignment:
    assignment_id: str
    researcher_id: str
    project_id: str
    role: str
    scopes: tuple[str, ...]
    approved_by: str
    approved_at_utc: str
    expires_at_utc: str
    status: str = "active"


def _aware(value):
    return (
        isinstance(value, datetime)
        and value.tzinfo is not None
        and value.utcoffset() is not None
    )


def validate_researcher_profile(profile: ResearcherProfile) -> list[str]:
    if not isinstance(profile, ResearcherProfile):
        raise TypeError("profile must be a ResearcherProfile")
    errors = []
    for name in ("researcher_id", "display_name", "affiliation"):
        value = getattr(profile, name)
        if not isinstance(value, str) or not value.strip():
            errors.append(f"{name} is required")
    if (
        not isinstance(profile.country_code, str)
        or len(profile.country_code) != 2
        or not profile.country_code.isalpha()
    ):
        errors.append("country_code must be a two-letter country code")
    if not isinstance(profile.account_status, str) or profile.account_status not in ACCOUNT_STATUSES:
        errors.append("account status is not recognized")
    for name in ("identity_verified", "affiliation_verified",
                 "listing_consent", "demo_record"):
        if type(getattr(profile, name)) is not bool:
            errors.append(f"{name} must be boolean")
    return errors


def public_researcher_profiles(profiles) -> list[ResearcherProfile]:
    return [
        profile for profile in profiles
        if not validate_researcher_profile(profile)
        and profile.account_status == "active"
        and profile.identity_verified is True
        and profile.affiliation_verified is True
        and profile.listing_consent is True
        and profile.demo_record is False
    ]


def approve_role_assignment(
    profile: ResearcherProfile,
    *,
    assignment_id: str,
    project_id: str,
    role: str,
    scopes: tuple[str, ...],
    approved_by: str,
    now: datetime,
    expires_at: datetime,
    project_approved: bool,
    ethics_approved: bool,
    data_management_plan: bool,
) -> RoleAssignment:
    errors = validate_researcher_profile(profile)
    if errors:
        raise ValueError("; ".join(errors))
    if profile.account_status != "active":
        raise ValueError("researcher account must be active")
    if profile.identity_verified is not True:
        raise ValueError("researcher identity must be verified")
    if profile.demo_record:
        raise ValueError("demo profiles cannot receive real project permissions")
    if not all((project_approved, ethics_approved, data_management_plan)):
        raise ValueError("project, ethics and data-management approvals are required")
    if not isinstance(assignment_id, str) or not assignment_id.strip():
        raise ValueError("assignment_id is required")
    if not isinstance(project_id, str) or not project_id.strip():
        raise ValueError("project_id is required")
    if not isinstance(role, str) or role not in ROLES:
        raise ValueError("role is not recognized")
    if not isinstance(scopes, tuple) or not scopes:
        raise ValueError("at least one permission scope is required")
    if any(not isinstance(scope, str) or scope not in SCOPES for scope in scopes):
        raise ValueError("one or more permission scopes are not recognized")
    if len(set(scopes)) != len(scopes):
        raise ValueError("permission scopes must be unique")
    if not set(scopes).issubset(ROLE_SCOPES[role]):
        raise ValueError("requested scopes exceed the selected role's permissions")
    if not isinstance(approved_by, str) or not approved_by.strip():
        raise ValueError("authorized reviewer identity is required")
    if not _aware(now) or not _aware(expires_at):
        raise ValueError("timezone-aware approval and expiry times are required")
    start = now.astimezone(timezone.utc)
    end = expires_at.astimezone(timezone.utc)
    if end <= start:
        raise ValueError("permission expiry must be after approval time")
    return RoleAssignment(
        assignment_id=assignment_id.strip(),
        researcher_id=profile.researcher_id,
        project_id=project_id.strip(),
        role=role,
        scopes=tuple(scopes),
        approved_by=approved_by.strip(),
        approved_at_utc=start.replace(microsecond=0).isoformat(),
        expires_at_utc=end.replace(microsecond=0).isoformat(),
    )


def assignment_is_current(assignment: RoleAssignment, now: datetime) -> bool:
    if not isinstance(assignment, RoleAssignment) or not _aware(now):
        return False
    if assignment.status != "active":
        return False
    try:
        expiry = datetime.fromisoformat(assignment.expires_at_utc)
    except (TypeError, ValueError):
        return False
    return _aware(expiry) and now.astimezone(timezone.utc) < expiry.astimezone(timezone.utc)


def has_project_permission(
    assignment: RoleAssignment, *, researcher_id: str,
    project_id: str, scope: str, now: datetime,
) -> bool:
    return (
        assignment_is_current(assignment, now)
        and assignment.researcher_id == researcher_id
        and assignment.project_id == project_id
        and scope in assignment.scopes
    )


def render_researcher_roles(st):
    st.title("Global Researcher Identity, Roles & Permissions")
    st.caption("Research World · identity and least-privilege governance preview")
    st.warning(
        "Owner-only preview. No researcher identity is verified and no live "
        "accounts, project permissions or dataset access are provisioned."
    )
    st.subheader("Researcher identity checks")
    st.markdown(
        "- Verify identity through an approved institutional or jurisdictional process.\n"
        "- Verify affiliation separately; an email domain alone is not proof.\n"
        "- Distinguish self-declared, pending, verified, suspended and revoked states.\n"
        "- Publish a profile only after explicit listing consent."
    )
    st.subheader("Project roles and least privilege")
    for role in sorted(ROLE_SCOPES):
        st.markdown(f"- **{role.replace('_', ' ').title()}** — " +
                    ", ".join(sorted(ROLE_SCOPES[role])))
    st.subheader("Approval and lifecycle")
    st.markdown(
        "- Require project approval, applicable ethics approval and a data-management plan.\n"
        "- Approve only scopes needed for the researcher's assigned duties.\n"
        "- Record reviewer, rationale, timestamps and expiry; revoke access when status changes.\n"
        "- Keep clinical-care access separate from research permissions."
    )
    st.metric("Live verified researcher accounts", 0)
    st.metric("Live project permission grants", 0)
    st.info(
        "This is a policy preview, not an identity provider or authorization server. "
        "Production requires secure authentication, institutional verification, "
        "server-side enforcement, immutable audit logs and independent security review."
    )
