"""Research quality, reproducibility and evidence validation preview.

This module validates metadata and checklists only. It does not certify
scientific truth, reproduce analyses, verify external evidence, or store data.
"""
from __future__ import annotations
from dataclasses import dataclass
from typing import Tuple
from urllib.parse import urlparse

PROTOCOL_STATUSES={"draft","preregistered","approved","completed","withdrawn"}
EVIDENCE_STATES={"planned","collected","analysed","independently_replicated"}
REQUIRED_REPRODUCIBILITY_FIELDS={"protocol_version","analysis_plan_version","code_version","environment","data_dictionary_version","random_seed","dataset_checksum","ethics_reference","consent_reference"}
CLAIM_TYPES={"descriptive","associational","causal","mechanistic","clinical"}

@dataclass(frozen=True)
class ProtocolRecord:
    protocol_id:str
    title:str
    version:str
    research_question:str
    hypothesis:str
    primary_outcome:str
    analysis_plan_version:str
    preregistration_url:str=""
    status:str="draft"
    ethics_status:str="not_assessed"
    consent_required:bool=True
    consent_model_defined:bool=False
    demo_record:bool=False

@dataclass(frozen=True)
class ReproducibilityManifest:
    protocol_version:str
    analysis_plan_version:str
    code_version:str
    environment:str
    data_dictionary_version:str
    random_seed:str
    dataset_checksum:str
    ethics_reference:str
    consent_reference:str
    deviations_documented:bool=False
    independent_review:bool=False

@dataclass(frozen=True)
class EvidenceClaim:
    claim_id:str
    claim_text:str
    claim_type:str
    evidence_state:str
    source_url:str
    limitations:str
    reviewer_role:str
    demo_record:bool=False

def _https(value):
    try:
        parsed=urlparse(value)
        return parsed.scheme=="https" and bool(parsed.netloc)
    except (TypeError,ValueError):
        return False

def validate_protocol(record):
    if not isinstance(record,ProtocolRecord): return ["protocol record is invalid"]
    errors=[]
    for field in ("protocol_id","title","version","research_question","primary_outcome","analysis_plan_version"):
        value=getattr(record,field)
        if not isinstance(value,str) or not value.strip(): errors.append(field+" is required")
    if record.status not in PROTOCOL_STATUSES: errors.append("protocol status is invalid")
    if record.ethics_status not in {"not_assessed","pending","approved","not_required_with_rationale","rejected"}:
        errors.append("ethics status is invalid")
    if type(record.consent_required) is not bool or type(record.consent_model_defined) is not bool:
        errors.append("consent flags must be boolean")
    if record.consent_required and record.status in {"preregistered","approved","completed"} and not record.consent_model_defined:
        errors.append("consent model must be defined before this protocol stage")
    if record.status in {"approved","completed"} and record.ethics_status not in {"approved","not_required_with_rationale"}:
        errors.append("applicable ethics determination is required")
    if record.preregistration_url and not _https(record.preregistration_url):
        errors.append("preregistration URL must use HTTPS")
    if type(record.demo_record) is not bool: errors.append("demo_record must be boolean")
    return errors

def reproducibility_checklist(manifest):
    if not isinstance(manifest,ReproducibilityManifest):
        return {"complete":False,"missing":sorted(REQUIRED_REPRODUCIBILITY_FIELDS),"warnings":["manifest is invalid"]}
    missing=[]
    for field in sorted(REQUIRED_REPRODUCIBILITY_FIELDS):
        value=getattr(manifest,field,None)
        if not isinstance(value,str) or not value.strip(): missing.append(field)
    if manifest.dataset_checksum and len(manifest.dataset_checksum.strip())<16:
        missing.append("dataset_checksum (expected a documented checksum)")
    warnings=[]
    if not manifest.deviations_documented: warnings.append("protocol deviations have not been documented")
    if not manifest.independent_review: warnings.append("independent review or replication has not been recorded")
    return {"complete":not missing,"missing":missing,"warnings":warnings,
            "replication_claimed":False}

def validate_evidence_claim(claim):
    if not isinstance(claim,EvidenceClaim): return ["evidence claim is invalid"]
    errors=[]
    for field in ("claim_id","claim_text","limitations","reviewer_role"):
        value=getattr(claim,field)
        if not isinstance(value,str) or not value.strip(): errors.append(field+" is required")
    if claim.claim_type not in CLAIM_TYPES: errors.append("claim type is invalid")
    if claim.evidence_state not in EVIDENCE_STATES: errors.append("evidence state is invalid")
    if not _https(claim.source_url): errors.append("evidence source must be an HTTPS URL")
    if claim.evidence_state=="independently_replicated" and not claim.limitations.strip():
        errors.append("replication limitations must be documented")
    if type(claim.demo_record) is not bool: errors.append("demo_record must be boolean")
    return errors

def evidence_summary(claims):
    valid=[c for c in claims if not validate_evidence_claim(c) and not c.demo_record]
    counts={state:sum(1 for c in valid if c.evidence_state==state) for state in sorted(EVIDENCE_STATES)}
    return {"valid_claims":len(valid),"by_evidence_state":counts,
            "causal_claims":sum(1 for c in valid if c.claim_type=="causal"),
            "notice":"Evidence state is recorded metadata, not independent verification or a certainty grade."}

def render_research_quality(st):
    st.title("Global Research Quality, Reproducibility & Evidence Validation")
    st.caption("Research World · scientific quality workflow preview")
    st.warning("Preview only. No datasets, manuscripts, preregistrations or external evidence registries are connected.")
    st.subheader("Protocol quality")
    st.markdown("Version research questions, hypotheses, primary outcomes, analysis plans, ethics determinations and consent models.")
    st.subheader("Reproducibility manifest")
    st.markdown("Record protocol and analysis-plan versions, code version, computing environment, data dictionary, random seed and dataset checksum.")
    st.subheader("Deviation and replication log")
    st.markdown("Document deviations transparently and distinguish internal review from independent replication.")
    st.subheader("Evidence validation")
    st.markdown("Track source links, claim types, evidence states and limitations. A recorded state is not a scientific-certainty score.")
    st.metric("Connected evidence registries",0)
