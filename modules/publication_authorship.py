"""Research publication, authorship and manuscript workflow preview.

This module tracks declarations and workflow state only. It is not a journal,
plagiarism detector, authorship adjudicator, DOI registry or submission API.
"""
from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import datetime, timezone

STAGES = {"idea", "drafting", "internal_review", "ready_for_submission",
          "submitted", "peer_review", "revision", "accepted", "published", "withdrawn"}
CONTRIBUTIONS = {
    "conceptualization", "methodology", "software", "validation",
    "formal_analysis", "investigation", "resources", "data_curation",
    "writing_original_draft", "writing_review_editing", "visualization",
    "supervision", "project_administration", "funding_acquisition",
}
AUTHOR_ROLES = {"author", "corresponding_author", "contributor", "acknowledged"}
REVIEW_STATES = {"not_started", "invited", "in_progress", "completed", "declined"}
DECISIONS = {"accept", "minor_revision", "major_revision", "reject", "not_recorded"}


@dataclass(frozen=True)
class Manuscript:
    manuscript_id: str
    project_id: str
    title: str
    version: int
    owner_id: str
    stage: str = "idea"
    abstract: str = ""
    target_journal: str = ""
    created_at_utc: str = ""


@dataclass(frozen=True)
class AuthorContribution:
    manuscript_id: str
    researcher_id: str
    contributions: tuple[str, ...]
    role: str
    order_proposal: int
    confirmed: bool = False


@dataclass(frozen=True)
class AuthorshipAgreement:
    manuscript_id: str
    version: int
    criteria: str
    author_order_agreed: bool
    agreed_by_researcher_ids: tuple[str, ...]
    recorded_at_utc: str


@dataclass(frozen=True)
class ReviewRecord:
    manuscript_id: str
    version: int
    reviewer_id: str
    state: str
    decision: str = "not_recorded"
    comments_reference: str = ""


@dataclass(frozen=True)
class PublicationRecord:
    manuscript_id: str
    title: str
    journal: str
    publication_date: str
    doi: str
    verified: bool = False


def _text(value):
    return isinstance(value, str) and bool(value.strip())


def _aware(value):
    return isinstance(value, datetime) and value.tzinfo is not None and value.utcoffset() is not None


def validate_manuscript(item: Manuscript) -> list[str]:
    if not isinstance(item, Manuscript):
        raise TypeError("item must be a Manuscript")
    errors = []
    for field in ("manuscript_id", "project_id", "title", "owner_id"):
        if not _text(getattr(item, field)):
            errors.append(f"{field} is required")
    if type(item.version) is not int or item.version < 1:
        errors.append("version must be a positive integer")
    if item.stage not in STAGES:
        errors.append("stage is not recognized")
    if item.stage in {"ready_for_submission", "submitted", "peer_review", "revision", "accepted", "published"}:
        if not _text(item.abstract):
            errors.append("abstract is required at this stage")
    return errors


def create_manuscript(item: Manuscript, *, now: datetime) -> Manuscript:
    errors = validate_manuscript(item)
    if errors:
        raise ValueError("; ".join(errors))
    if not _aware(now):
        raise ValueError("creation time must be timezone-aware")
    return replace(item, created_at_utc=now.astimezone(timezone.utc).replace(microsecond=0).isoformat())


def advance_stage(item: Manuscript, *, next_stage: str) -> Manuscript:
    if validate_manuscript(item):
        raise ValueError("manuscript is invalid")
    if next_stage not in STAGES:
        raise ValueError("unknown manuscript stage")
    order = ["idea", "drafting", "internal_review", "ready_for_submission",
             "submitted", "peer_review", "revision", "accepted", "published"]
    if next_stage == "withdrawn":
        if item.stage in {"published", "withdrawn"}:
            raise ValueError("published or withdrawn manuscripts cannot be withdrawn through this workflow")
    elif item.stage == "withdrawn" or order.index(next_stage) != order.index(item.stage) + 1:
        raise ValueError("stage transition is not allowed")
    return replace(item, stage=next_stage)


def validate_author_contribution(record: AuthorContribution) -> list[str]:
    if not isinstance(record, AuthorContribution):
        raise TypeError("record must be AuthorContribution")
    errors = []
    if not _text(record.manuscript_id) or not _text(record.researcher_id):
        errors.append("manuscript and researcher identifiers are required")
    if not isinstance(record.contributions, tuple) or not record.contributions:
        errors.append("at least one contribution is required")
    elif any(c not in CONTRIBUTIONS for c in record.contributions):
        errors.append("unknown contribution type")
    if record.role not in AUTHOR_ROLES:
        errors.append("author role is not recognized")
    if type(record.order_proposal) is not int or record.order_proposal < 1:
        errors.append("order proposal must be a positive integer")
    if type(record.confirmed) is not bool:
        errors.append("confirmation must be boolean")
    return errors


def validate_authorship_agreement(record: AuthorshipAgreement) -> list[str]:
    if not isinstance(record, AuthorshipAgreement):
        raise TypeError("record must be AuthorshipAgreement")
    errors = []
    if not _text(record.manuscript_id) or not _text(record.criteria):
        errors.append("manuscript and authorship criteria are required")
    if type(record.version) is not int or record.version < 1:
        errors.append("version must be positive")
    if type(record.author_order_agreed) is not bool:
        errors.append("author order agreement must be boolean")
    if not isinstance(record.agreed_by_researcher_ids, tuple):
        errors.append("agreement participants must be a tuple")
    elif len(set(record.agreed_by_researcher_ids)) != len(record.agreed_by_researcher_ids):
        errors.append("agreement participants must be unique")
    if not _text(record.recorded_at_utc):
        errors.append("recorded timestamp is required")
    return errors


def authorship_readiness(records, agreement: AuthorshipAgreement) -> dict:
    errors = validate_authorship_agreement(agreement)
    if errors:
        return {"ready": False, "reasons": errors}
    relevant = [r for r in records if isinstance(r, AuthorContribution)
                and r.manuscript_id == agreement.manuscript_id
                and r.role in {"author", "corresponding_author"}]
    ids = {r.researcher_id for r in relevant if r.confirmed and not validate_author_contribution(r)}
    reasons = []
    if not relevant:
        reasons.append("No author contribution records")
    if any(not r.confirmed for r in relevant):
        reasons.append("Some author contributions are not confirmed")
    if not agreement.author_order_agreed:
        reasons.append("Author order has not been agreed")
    if not set(agreement.agreed_by_researcher_ids).issubset(ids):
        reasons.append("Agreement signatories must have confirmed author contribution records")
    if not ids.issubset(set(agreement.agreed_by_researcher_ids)):
        reasons.append("Every listed author must be included in the agreement record")
    return {"ready": not reasons, "reasons": reasons}


def validate_review(record: ReviewRecord) -> list[str]:
    if not isinstance(record, ReviewRecord):
        raise TypeError("record must be ReviewRecord")
    errors = []
    if not _text(record.manuscript_id) or not _text(record.reviewer_id):
        errors.append("manuscript and reviewer identifiers are required")
    if type(record.version) is not int or record.version < 1:
        errors.append("version must be positive")
    if record.state not in REVIEW_STATES:
        errors.append("review state is not recognized")
    if record.decision not in DECISIONS:
        errors.append("decision is not recognized")
    if record.decision != "not_recorded" and record.state != "completed":
        errors.append("a decision can only be recorded for a completed review")
    return errors


def validate_publication(record: PublicationRecord) -> list[str]:
    if not isinstance(record, PublicationRecord):
        raise TypeError("record must be PublicationRecord")
    errors = []
    for field in ("manuscript_id", "title", "journal", "publication_date", "doi"):
        if not _text(getattr(record, field)):
            errors.append(f"{field} is required")
    doi = record.doi.strip().lower()
    if doi and not (doi.startswith("10.") and "/" in doi and len(doi) > 7):
        errors.append("DOI format is not recognized")
    if type(record.verified) is not bool:
        errors.append("verified must be boolean")
    return errors


def render_publication_studio(st):
    st.title("Global Research Publication & Authorship Studio")
    st.caption("Research World · manuscript workflow and contribution transparency")
    st.warning(
        "Preview only. No journal submission, DOI verification, plagiarism scan, "
        "peer-review decision or authorship adjudication is performed."
    )
    st.subheader("Manuscript lifecycle")
    st.markdown(
        "Idea → Drafting → Internal review → Submission readiness → Submitted → "
        "Peer review → Revision → Accepted → Published"
    )
    st.subheader("Authorship and contributions")
    st.markdown(
        "Record CRediT-style contributions, version the author list, agree criteria "
        "early and ask each author to confirm their own contribution. Author order "
        "must be mutually agreed; the platform does not decide authorship."
    )
    st.subheader("Peer review and journal tracking")
    st.markdown(
        "Track journal, submission date, manuscript version, reviewer status, "
        "editorial decision and revision deadlines. Keep confidential reviewer "
        "comments in the journal's authorized system."
    )
    st.subheader("Publication metadata")
    st.markdown("Store journal citation and DOI metadata, then verify it against the publisher or DOI registry.")
    st.metric("Live journal integrations", 0)
    st.metric("Verified DOI records", 0)
    st.info("Production requires secure manuscript storage, access controls, audit history and publisher/DOI integrations.")
