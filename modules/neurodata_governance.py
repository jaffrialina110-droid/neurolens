"""NeuroData standards and privacy-preserving analytics design preview.

No patient data is collected, transformed, exported, or transmitted here.
"""
from __future__ import annotations
from dataclasses import dataclass
from urllib.parse import urlparse

DATA_TYPES={"task_observation","self_report","research_measure","clinical_record","device_signal"}
IDENTIFIER_CLASSES={"none","direct","quasi_identifier","coded"}
TRANSFORMATIONS={"none","aggregation","generalization","pseudonymization","de_identification"}
PURPOSES={"research","care_quality","public_health","patient_access"}
ACCESS_LEVELS={"metadata_only","aggregate","approved_row_level"}
STATUSES={"draft","review","approved","rejected","expired"}

@dataclass(frozen=True)
class DataAsset:
    asset_id:str
    title:str
    data_type:str
    jurisdiction:str
    purpose:str
    identifier_class:str
    transformation:str
    access_level:str
    owner_role:str
    source_url:str=""
    demo_record:bool=False

@dataclass(frozen=True)
class GovernanceReview:
    asset_id:str
    consent_basis:str
    ethics_status:str
    legal_basis:str
    retention_policy:str
    minimum_necessary:bool
    disclosure_risk_review:bool
    reviewer_role:str
    status:str="draft"

def _https(value):
    try:
        p=urlparse(value)
        return p.scheme=="https" and bool(p.netloc)
    except (TypeError,ValueError):
        return False

def validate_asset(asset):
    if not isinstance(asset,DataAsset): return ["asset record is invalid"]
    errors=[]
    for f in ("asset_id","title","jurisdiction","owner_role"):
        v=getattr(asset,f)
        if not isinstance(v,str) or not v.strip(): errors.append(f+" is required")
    if asset.data_type not in DATA_TYPES: errors.append("data type is invalid")
    if asset.purpose not in PURPOSES: errors.append("purpose is invalid")
    if asset.identifier_class not in IDENTIFIER_CLASSES: errors.append("identifier class is invalid")
    if asset.transformation not in TRANSFORMATIONS: errors.append("transformation is invalid")
    if asset.access_level not in ACCESS_LEVELS: errors.append("access level is invalid")
    if asset.source_url and not _https(asset.source_url): errors.append("source URL must use HTTPS")
    if asset.access_level=="aggregate" and asset.transformation not in {"aggregation","generalization","de_identification"}:
        errors.append("aggregate access requires an aggregation or disclosure-control transformation")
    if asset.identifier_class in {"direct","quasi_identifier"} and asset.access_level=="approved_row_level":
        errors.append("row-level access with direct or quasi-identifiers is blocked in this preview")
    return errors

def validate_review(review):
    if not isinstance(review,GovernanceReview): return ["governance review is invalid"]
    errors=[]
    for f in ("asset_id","consent_basis","legal_basis","retention_policy","reviewer_role"):
        v=getattr(review,f)
        if not isinstance(v,str) or not v.strip(): errors.append(f+" is required")
    if review.ethics_status not in {"not_assessed","not_required_with_rationale","approved","rejected"}:
        errors.append("ethics status is invalid")
    if review.status not in STATUSES: errors.append("review status is invalid")
    if review.minimum_necessary is not True: errors.append("minimum-necessary review is required")
    if review.disclosure_risk_review is not True: errors.append("disclosure-risk review is required")
    return errors

def analytics_access_decision(asset,review):
    blockers=validate_asset(asset)+validate_review(review)
    if isinstance(asset,DataAsset) and isinstance(review,GovernanceReview):
        if asset.asset_id!=review.asset_id: blockers.append("governance review does not match data asset")
        if review.status!="approved": blockers.append("governance review is not approved")
        if review.consent_basis.strip().lower() in {"none","unknown",""}: blockers.append("valid consent or documented alternative basis is required")
        if asset.purpose=="research" and review.ethics_status not in {"approved","not_required_with_rationale"}:
            blockers.append("research ethics determination is required")
        if asset.identifier_class=="direct" and asset.transformation not in {"pseudonymization","de_identification","aggregation"}:
            blockers.append("direct identifiers require an approved privacy transformation")
    return {"eligible_for_governed_review":not blockers,"blockers":tuple(blockers),
            "notice":"Policy preview only; not anonymization certification, legal advice, ethics approval, access enforcement, or permission to process real data."}

def public_asset_catalogue(assets):
    return tuple(a for a in assets if not a.demo_record and not validate_asset(a) and a.access_level=="metadata_only")

def render_neurodata_hub(st):
    st.title("Global NeuroData Standards, Privacy & Secure Analytics")
    st.caption("Research World · governed data design")
    st.warning("Preview only. No participant records, hospital systems, device feeds, exports or analytics datasets are connected.")
    st.subheader("Global data dictionary")
    st.markdown("Separate task observations, self-reports, research measures, clinical records and device signals. Document units, versions and jurisdiction.")
    st.subheader("Privacy transformation planning")
    st.markdown("Track direct identifiers, quasi-identifiers, aggregation, generalization, pseudonymization and de-identification separately.")
    st.subheader("Governed analytics access")
    st.markdown("Record purpose, consent or alternative legal basis, ethics determination, retention, minimum-necessary review and disclosure-risk assessment.")
    st.subheader("Secure research exports")
    st.markdown("Design metadata-only, aggregate and approved row-level access tiers. This preview does not create or export datasets.")
    st.metric("Connected external data sources",0)
