"""Research transparency, peer review and scientific integrity workflow preview.

Metadata/checklist preview only. It does not adjudicate misconduct or provide
confidential manuscript handling, legal advice, or journal editorial services.
"""
from __future__ import annotations
from dataclasses import dataclass
from typing import Tuple
from urllib.parse import urlparse

TRANSPARENCY_STATES={"not_provided","declared","documented","independently_verified"}
REVIEW_STATES={"draft","invited","accepted","declined","in_review","report_submitted","closed"}
DECISIONS={"pending","minor_revision","major_revision","accept","reject","withdrawn"}
CONCERN_TYPES={"correction","expression_of_concern","retraction","integrity_concern"}
CONCERN_STATES={"reported","under_independent_review","action_recommended","resolved","closed_no_finding","referred_to_institution"}

@dataclass(frozen=True)
class TransparencyDeclaration:
    record_id:str
    funding:str
    conflicts_of_interest:str
    data_availability:str
    code_availability:str
    materials_availability:str
    preregistration:str
    protocol_deviations:str
    evidence_state:str="declared"
    demo_record:bool=False

@dataclass(frozen=True)
class PeerReviewRecord:
    review_id:str
    manuscript_id:str
    reviewer_id:str
    invitation_consent:bool
    confidentiality_acknowledged:bool
    anonymization_mode:str
    status:str="invited"
    report_reference:str=""
    editorial_decision:str="pending"
    demo_record:bool=False

@dataclass(frozen=True)
class IntegrityCase:
    case_id:str
    concern_type:str
    summary:str
    source_url:str
    independent_handler:str
    status:str="reported"
    public_statement_approved:bool=False
    demo_record:bool=False

def _https(value):
    try:
        p=urlparse(value)
        return p.scheme=="https" and bool(p.netloc)
    except (TypeError,ValueError):
        return False

def validate_transparency(record):
    if not isinstance(record,TransparencyDeclaration):
        return ["transparency declaration is invalid"]
    errors=[]
    for field in ("record_id","funding","conflicts_of_interest","data_availability","code_availability","materials_availability","preregistration","protocol_deviations"):
        value=getattr(record,field)
        if not isinstance(value,str) or not value.strip():
            errors.append(field+" must be explicitly declared (use 'none' or 'not applicable' where appropriate)")
    if record.evidence_state not in TRANSPARENCY_STATES:
        errors.append("evidence state is invalid")
    if type(record.demo_record) is not bool:
        errors.append("demo_record must be boolean")
    return errors

def peer_review_readiness(record):
    if not isinstance(record,PeerReviewRecord):
        return {"ready":False,"blockers":["peer review record is invalid"]}
    blockers=[]
    for field in ("review_id","manuscript_id","reviewer_id"):
        value=getattr(record,field)
        if not isinstance(value,str) or not value.strip(): blockers.append(field+" is required")
    if record.invitation_consent is not True: blockers.append("reviewer invitation acceptance/consent is required")
    if record.confidentiality_acknowledged is not True: blockers.append("confidentiality acknowledgement is required")
    if record.anonymization_mode not in {"single_blind","double_blind","open","not_applicable"}: blockers.append("anonymization mode is invalid")
    if record.status not in REVIEW_STATES: blockers.append("review status is invalid")
    if record.editorial_decision not in DECISIONS: blockers.append("editorial decision is invalid")
    if record.status in {"report_submitted","closed"} and not record.report_reference.strip():
        blockers.append("review report reference is required")
    return {"ready":not blockers,"blockers":blockers,"editorial_decision":record.editorial_decision}

def validate_integrity_case(case):
    if not isinstance(case,IntegrityCase): return ["integrity case is invalid"]
    errors=[]
    for field in ("case_id","summary","independent_handler"):
        value=getattr(case,field)
        if not isinstance(value,str) or not value.strip(): errors.append(field+" is required")
    if case.concern_type not in CONCERN_TYPES: errors.append("concern type is invalid")
    if case.status not in CONCERN_STATES: errors.append("case status is invalid")
    if not _https(case.source_url): errors.append("source reference must use HTTPS")
    if type(case.public_statement_approved) is not bool or type(case.demo_record) is not bool:
        errors.append("case flags must be boolean")
    if case.status=="under_independent_review" and not case.independent_handler.strip():
        errors.append("independent handler is required")
    return errors

def integrity_case_summary(cases):
    valid=[c for c in cases if not validate_integrity_case(c) and not c.demo_record]
    return {"case_count":len(valid),
            "by_status":{s:sum(1 for c in valid if c.status==s) for s in sorted(CONCERN_STATES)},
            "automated_misconduct_finding":False,
            "notice":"A concern record is not a finding. Allegations require fair, independent institutional or editorial processes."}

def render_research_transparency(st):
    st.title("Global Research Transparency, Peer Review & Scientific Integrity Hub")
    st.caption("Research World · integrity and publication governance preview")
    st.warning("Preview only. Do not upload confidential manuscripts, participant data, identity documents or unredacted allegations.")
    st.subheader("Transparency declarations")
    st.markdown("Record funding, conflicts of interest, data/code/material availability, preregistration and protocol deviations. Distinguish declared, documented and independently verified information.")
    st.subheader("Peer review workflow")
    st.markdown("Track reviewer invitation and consent, confidentiality acknowledgement, anonymization mode, report reference and editorial decision. Reviewer confidentiality must be protected.")
    st.subheader("Corrections and integrity concerns")
    st.markdown("Track corrections, expressions of concern, retractions and referrals for independent review. No automated misconduct findings or public allegations.")
    st.info("Authorship disputes and suspected misconduct must be referred to an independent journal or institutional process; this preview does not adjudicate them.")
