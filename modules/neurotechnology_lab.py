"""Neurotechnology and digital health innovation lab preview."""
from __future__ import annotations
from dataclasses import dataclass
from datetime import date
from urllib.parse import urlparse

DEVICE_TYPES={"wearable","mobile_app","software_as_medical_device","neurofeedback","sensor","assistive_technology","research_instrument","other"}
DEVELOPMENT_STAGES={"concept","design","bench_prototype","usability_testing","pilot_study","clinical_evaluation","regulatory_review","released","paused"}
RISK_TYPES={"clinical_safety","privacy","cybersecurity","measurement_validity","bias_accessibility","human_factors","research_ethics","regulatory","interoperability"}
RISK_STATES={"open","mitigating","accepted","closed"}
EVIDENCE_TYPES={"bench_test","usability","feasibility","observational","randomized_trial","systematic_review","regulatory_documentation"}
EVIDENCE_STATES={"planned","in_progress","completed","independently_reviewed"}
REGULATORY_STATES={"not_assessed","assessment_required","in_review","cleared_or_approved","not_applicable"}
DATA_TYPES={"none","anonymous_aggregate","pseudonymous_research","identifiable_personal","health_data","biometric_data"}

@dataclass(frozen=True)
class HealthInnovation:
    innovation_id:str
    name:str
    description:str
    device_type:str
    development_stage:str
    intended_use:str
    intended_users:str
    country_code:str
    owner_id:str
    listing_consent:bool=False
    demo_record:bool=False
    data_types:tuple[str,...]=("none",)
    source_url:str=""

@dataclass(frozen=True)
class SafetyRisk:
    risk_id:str
    innovation_id:str
    category:str
    description:str
    mitigation:str
    accountable_owner:str
    status:str="open"

@dataclass(frozen=True)
class ValidationStudy:
    study_id:str
    innovation_id:str
    study_type:str
    research_question:str
    protocol_version:str
    ethics_status:str
    consent_status:str
    target_population:str
    status:str="planned"

@dataclass(frozen=True)
class EvidenceRecord:
    evidence_id:str
    innovation_id:str
    evidence_type:str
    summary:str
    source_url:str
    evidence_status:str="planned"
    reviewer:str=""

@dataclass(frozen=True)
class RegulatoryRecord:
    innovation_id:str
    jurisdiction:str
    classification_basis:str
    status:str="not_assessed"
    reviewer:str=""
    review_date:str=""

def _https(url):
    try:
        p=urlparse(url)
        return p.scheme=="https" and bool(p.netloc)
    except (TypeError,ValueError): return False

def validate_innovation(item):
    if not isinstance(item,HealthInnovation): return ["innovation record is invalid"]
    errors=[]
    for field in ("innovation_id","name","description","intended_use","intended_users","country_code","owner_id"):
        value=getattr(item,field)
        if not isinstance(value,str) or not value.strip(): errors.append(field+" is required")
    if item.device_type not in DEVICE_TYPES: errors.append("device type is invalid")
    if item.development_stage not in DEVELOPMENT_STAGES: errors.append("development stage is invalid")
    if not isinstance(item.country_code,str) or len(item.country_code)!=2 or not item.country_code.isalpha(): errors.append("country code must be two letters")
    if not item.data_types or any(x not in DATA_TYPES for x in item.data_types): errors.append("data type classification is invalid")
    if item.source_url and not _https(item.source_url): errors.append("source URL must use HTTPS")
    return errors

def discoverable_innovations(items):
    return tuple(x for x in items if not validate_innovation(x) and x.listing_consent and not x.demo_record and x.development_stage not in {"paused"})

def validate_risk(risk):
    if not isinstance(risk,SafetyRisk): return ["risk record is invalid"]
    errors=[]
    for field in ("risk_id","innovation_id","description","mitigation","accountable_owner"):
        value=getattr(risk,field)
        if not isinstance(value,str) or not value.strip(): errors.append(field+" is required")
    if risk.category not in RISK_TYPES: errors.append("risk category is invalid")
    if risk.status not in RISK_STATES: errors.append("risk status is invalid")
    return errors

def validate_study(study):
    if not isinstance(study,ValidationStudy): return ["study record is invalid"]
    errors=[]
    for field in ("study_id","innovation_id","research_question","protocol_version","target_population"):
        value=getattr(study,field)
        if not isinstance(value,str) or not value.strip(): errors.append(field+" is required")
    if study.study_type not in EVIDENCE_TYPES: errors.append("study type is invalid")
    if study.ethics_status not in {"not_assessed","submitted","approved","not_required_with_rationale","rejected"}: errors.append("ethics status is invalid")
    if study.consent_status not in {"not_assessed","required","approved_form_ready","not_required_with_rationale"}: errors.append("consent status is invalid")
    if study.status not in {"planned","in_review","approved_to_start","active","completed","withdrawn"}: errors.append("study status is invalid")
    if study.status in {"approved_to_start","active","completed"} and study.ethics_status not in {"approved","not_required_with_rationale"}: errors.append("study cannot proceed without ethics approval or documented determination")
    if study.status in {"approved_to_start","active","completed"} and study.consent_status not in {"approved_form_ready","not_required_with_rationale"}: errors.append("study cannot proceed without consent readiness or documented determination")
    return errors

def validate_evidence(evidence):
    if not isinstance(evidence,EvidenceRecord): return ["evidence record is invalid"]
    errors=[]
    for field in ("evidence_id","innovation_id","summary"):
        value=getattr(evidence,field)
        if not isinstance(value,str) or not value.strip(): errors.append(field+" is required")
    if evidence.evidence_type not in EVIDENCE_TYPES: errors.append("evidence type is invalid")
    if evidence.evidence_status not in EVIDENCE_STATES: errors.append("evidence status is invalid")
    if evidence.source_url and not _https(evidence.source_url): errors.append("evidence source must use HTTPS")
    if evidence.evidence_status=="independently_reviewed" and not evidence.reviewer.strip(): errors.append("independent reviewer is required")
    return errors

def validate_regulatory_record(record):
    if not isinstance(record,RegulatoryRecord): return ["regulatory record is invalid"]
    errors=[]
    for field in ("innovation_id","jurisdiction","classification_basis"):
        value=getattr(record,field)
        if not isinstance(value,str) or not value.strip(): errors.append(field+" is required")
    if record.status not in REGULATORY_STATES: errors.append("regulatory status is invalid")
    if record.status=="cleared_or_approved":
        if not record.reviewer.strip(): errors.append("reviewer is required for a clearance or approval record")
        try: date.fromisoformat(record.review_date)
        except (TypeError,ValueError): errors.append("review date must be an ISO date")
    return errors

def readiness_check(item,risks,studies,evidence,regulatory):
    blockers=[]
    blockers.extend(validate_innovation(item))
    if not risks: blockers.append("at least one documented risk assessment is required")
    for x in risks: blockers.extend(validate_risk(x))
    for x in studies: blockers.extend(validate_study(x))
    for x in evidence: blockers.extend(validate_evidence(x))
    for x in regulatory: blockers.extend(validate_regulatory_record(x))
    if item.data_types and any(x in {"identifiable_personal","health_data","biometric_data","pseudonymous_research"} for x in item.data_types):
        if not any(s.ethics_status in {"approved","not_required_with_rationale"} and s.consent_status in {"approved_form_ready","not_required_with_rationale"} for s in studies):
            blockers.append("sensitive data requires a documented ethics and consent determination")
    return {"ready_for_internal_review":not blockers,"blockers":tuple(blockers),
            "disclaimer":"Internal readiness only; not clinical validation, regulatory clearance, certification or permission to deploy."}

def render_neurotechnology_lab(st):
    st.title("Neurotechnology & Digital Health Innovation Lab")
    st.caption("Research World · responsible development of brain and health technologies")
    st.warning("Preview only. No devices, sensors, clinical systems, patient records, regulatory databases or external research integrations are connected.")
    st.subheader("Innovation catalogue")
    st.markdown("Track wearables, mobile applications, neurofeedback concepts, assistive technologies, research instruments and software-based health tools.")
    st.subheader("Prototype development")
    st.markdown("Concept → design → bench prototype → usability testing → pilot → clinical evaluation → jurisdiction-specific regulatory review.")
    st.subheader("Safety and privacy")
    st.markdown("Assess clinical safety, cybersecurity, privacy, measurement validity, bias, accessibility, human factors and research ethics.")
    st.subheader("Validation studies")
    st.markdown("Record research questions, protocol versions, ethics determinations, consent readiness and study status. Human research cannot start without the required approvals.")
    st.subheader("Evidence and regulatory pathway")
    st.markdown("Separate bench, usability, feasibility, observational and trial evidence. Regulatory status must be reviewed for each intended use and jurisdiction.")
    st.metric("Live device and regulatory integrations",0)
