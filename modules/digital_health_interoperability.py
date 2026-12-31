"""Governed digital-health interoperability design preview.

This module models standards metadata and exchange readiness only. It does not
connect to an EHR, transmit FHIR resources, or store patient information.
"""
from __future__ import annotations
from dataclasses import dataclass
from urllib.parse import urlparse

FHIR_VERSIONS={"R4","R4B","R5"}
RESOURCE_TYPES={"Patient","Observation","Condition","MedicationRequest","Encounter","DiagnosticReport","Device","ResearchStudy","QuestionnaireResponse"}
EXCHANGE_PURPOSES={"direct_care","patient_access","research","public_health","operations"}
DATA_CLASSIFICATIONS={"synthetic","anonymous_aggregate","pseudonymous","identifiable","health_sensitive"}
TRANSPORTS={"none","https_api","bulk_export","secure_file_transfer"}
SECURITY_CONTROLS={"tls","oauth2","openid_connect","mfa","audit_log","consent_check","purpose_limitation","minimum_necessary","encryption_at_rest"}
IMPLEMENTATION_STATES={"draft","design_review","security_review","pilot_ready","approved_for_pilot","paused"}

@dataclass(frozen=True)
class InteroperabilityProfile:
    profile_id:str
    name:str
    fhir_version:str
    resource_types:tuple[str,...]
    exchange_purpose:str
    data_classification:str
    transport:str
    jurisdiction:str
    owner_id:str
    listing_consent:bool=False
    demo_record:bool=False
    implementation_state:str="draft"
    source_url:str=""

@dataclass(frozen=True)
class ExchangeGovernance:
    profile_id:str
    legal_basis:str
    consent_status:str
    ethics_status:str
    security_controls:tuple[str,...]
    data_minimization_review:bool
    retention_policy_id:str
    incident_contact_role:str

def _https(url):
    try:
        parsed=urlparse(url)
        return parsed.scheme=="https" and bool(parsed.netloc)
    except (TypeError,ValueError):
        return False

def validate_profile(profile):
    if not isinstance(profile,InteroperabilityProfile):
        return ["profile record is invalid"]
    errors=[]
    for field in ("profile_id","name","jurisdiction","owner_id"):
        value=getattr(profile,field)
        if not isinstance(value,str) or not value.strip():
            errors.append(field+" is required")
    if profile.fhir_version not in FHIR_VERSIONS:
        errors.append("FHIR version is unsupported")
    if not profile.resource_types or any(x not in RESOURCE_TYPES for x in profile.resource_types):
        errors.append("resource type selection is invalid")
    if profile.exchange_purpose not in EXCHANGE_PURPOSES:
        errors.append("exchange purpose is invalid")
    if profile.data_classification not in DATA_CLASSIFICATIONS:
        errors.append("data classification is invalid")
    if profile.transport not in TRANSPORTS:
        errors.append("transport is invalid")
    if profile.implementation_state not in IMPLEMENTATION_STATES:
        errors.append("implementation state is invalid")
    if profile.source_url and not _https(profile.source_url):
        errors.append("source URL must use HTTPS")
    return errors

def validate_governance(governance):
    if not isinstance(governance,ExchangeGovernance):
        return ["governance record is invalid"]
    errors=[]
    for field in ("profile_id","legal_basis","retention_policy_id","incident_contact_role"):
        value=getattr(governance,field)
        if not isinstance(value,str) or not value.strip():
            errors.append(field+" is required")
    if governance.consent_status not in {"not_assessed","not_required_with_rationale","approved","withdrawn"}:
        errors.append("consent status is invalid")
    if governance.ethics_status not in {"not_assessed","not_required_with_rationale","approved","rejected"}:
        errors.append("ethics status is invalid")
    if any(x not in SECURITY_CONTROLS for x in governance.security_controls):
        errors.append("security control is invalid")
    if governance.data_minimization_review is not True:
        errors.append("data minimization review is required")
    return errors

def exchange_readiness(profile,governance):
    blockers=validate_profile(profile)+validate_governance(governance)
    if isinstance(profile,InteroperabilityProfile) and isinstance(governance,ExchangeGovernance):
        if governance.profile_id!=profile.profile_id:
            blockers.append("governance record does not match profile")
        if profile.transport=="none":
            blockers.append("no exchange transport has been selected")
        if profile.data_classification in {"pseudonymous","identifiable","health_sensitive"}:
            if governance.consent_status not in {"approved","not_required_with_rationale"}:
                blockers.append("applicable consent determination is required")
            if governance.ethics_status not in {"approved","not_required_with_rationale"} and profile.exchange_purpose=="research":
                blockers.append("research ethics determination is required")
        required={"tls","oauth2","audit_log","purpose_limitation","minimum_necessary"}
        missing=required-set(governance.security_controls)
        if missing:
            blockers.append("required security controls missing: "+", ".join(sorted(missing)))
    return {"ready_for_design_review":not blockers,"blockers":tuple(blockers),
            "disclaimer":"Design readiness only; not FHIR conformance certification, legal approval, clinical-system access or permission to exchange real patient data."}

def discoverable_profiles(profiles):
    return tuple(p for p in profiles if not validate_profile(p) and p.listing_consent and not p.demo_record and p.implementation_state!="paused")

def render_interoperability_hub(st):
    st.title("Global Digital Health Interoperability Hub")
    st.caption("Research World · standards-aware data exchange design")
    st.warning("Preview only. No hospital, EHR, FHIR server, wearable, patient record or external health-data connection is active.")
    st.subheader("Standards and resource catalogue")
    st.markdown("Plan FHIR R4/R4B/R5 resource profiles, including Observation, Condition, MedicationRequest, Encounter and DiagnosticReport.")
    st.subheader("Exchange pathways")
    st.markdown("Document intended purpose, jurisdiction, transport, data classification and the minimum fields needed for each workflow.")
    st.subheader("Governance and security")
    st.markdown("Track legal basis, consent, research ethics where applicable, retention policy, incident ownership, OAuth2, TLS and audit logging.")
    st.subheader("Conformance and pilot readiness")
    st.markdown("Record implementation evidence and design blockers. This preview does not certify FHIR conformance or authorize real-data exchange.")
    st.metric("Live health-system integrations",0)
