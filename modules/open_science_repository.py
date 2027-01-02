"""Open-science repository and governed research-sharing preview."""
from __future__ import annotations
from dataclasses import dataclass
from urllib.parse import urlparse

RESOURCE_TYPES={"dataset","code","protocol","materials","preprint","publication"}
CLASSIFICATIONS={"public","deidentified","controlled","restricted"}
SHARING_MODES={"open","controlled","not_shareable"}
EVIDENCE_STATES={"self_reported","documented","independently_verified"}

@dataclass(frozen=True)
class RepositoryAsset:
    asset_id:str
    title:str
    resource_type:str
    owner_id:str
    country_code:str
    research_purpose:str
    classification:str
    sharing_mode:str
    consent_status:str
    ethics_status:str
    data_management_plan:bool
    deidentification_review:bool
    licence:str
    public_url:str=""
    evidence_state:str="self_reported"
    demo_record:bool=False

@dataclass(frozen=True)
class ShareRequest:
    request_id:str
    asset_id:str
    requester_id:str
    requester_role:str
    purpose:str
    requested_fields:tuple
    identity_verified:bool
    ethics_approval:bool
    data_management_plan:bool
    confidentiality_agreement:bool
    status:str="pending"

def _https(value):
    try:
        parsed=urlparse(value)
        return parsed.scheme=="https" and bool(parsed.netloc)
    except (TypeError,ValueError):
        return False

def validate_repository_asset(asset):
    if not isinstance(asset,RepositoryAsset): return ["repository asset is invalid"]
    errors=[]
    for field in ("asset_id","title","owner_id","research_purpose"):
        value=getattr(asset,field)
        if not isinstance(value,str) or not value.strip(): errors.append(field+" is required")
    if asset.resource_type not in RESOURCE_TYPES: errors.append("resource type is invalid")
    if asset.classification not in CLASSIFICATIONS: errors.append("classification is invalid")
    if asset.sharing_mode not in SHARING_MODES: errors.append("sharing mode is invalid")
    if asset.consent_status not in {"not_applicable","valid","withdrawn","missing"}: errors.append("consent status is invalid")
    if asset.ethics_status not in {"not_applicable","approved","pending","not_approved"}: errors.append("ethics status is invalid")
    if type(asset.data_management_plan) is not bool or type(asset.deidentification_review) is not bool: errors.append("governance flags must be boolean")
    if asset.evidence_state not in EVIDENCE_STATES: errors.append("evidence state is invalid")
    if asset.sharing_mode=="open":
        if asset.classification not in {"public","deidentified"}: errors.append("open sharing requires public or reviewed deidentified classification")
        if asset.consent_status not in {"valid","not_applicable"}: errors.append("valid purpose-specific consent is required for open sharing")
        if asset.ethics_status not in {"approved","not_applicable"}: errors.append("applicable ethics approval is required")
        if not asset.data_management_plan: errors.append("data management plan is required")
        if asset.classification=="deidentified" and not asset.deidentification_review: errors.append("de-identification and disclosure-risk review is required")
        if not isinstance(asset.licence,str) or not asset.licence.strip(): errors.append("open resource licence is required")
        if not _https(asset.public_url): errors.append("open resource URL must use HTTPS")
    if asset.sharing_mode=="controlled" and asset.classification not in {"controlled","deidentified"}:
        errors.append("controlled sharing requires controlled or deidentified classification")
    if asset.sharing_mode=="not_shareable" and asset.public_url:
        errors.append("non-shareable resource cannot expose a public URL")
    if type(asset.demo_record) is not bool: errors.append("demo_record must be boolean")
    return errors

def controlled_access_decision(asset,request):
    blockers=[]
    if validate_repository_asset(asset): blockers.append("repository asset metadata or governance is invalid")
    if asset.demo_record: blockers.append("demo assets cannot grant real access")
    if asset.sharing_mode!="controlled": blockers.append("asset is not configured for controlled sharing")
    for field in ("request_id","asset_id","requester_id","purpose"):
        value=getattr(request,field,None)
        if not isinstance(value,str) or not value.strip(): blockers.append(field+" is required")
    if getattr(request,"asset_id",None)!=asset.asset_id: blockers.append("request asset does not match")
    if getattr(request,"identity_verified",False) is not True: blockers.append("verified researcher identity is required")
    if getattr(request,"ethics_approval",False) is not True and asset.ethics_status!="not_applicable": blockers.append("applicable ethics approval is required")
    if getattr(request,"data_management_plan",False) is not True: blockers.append("request data management plan is required")
    if getattr(request,"confidentiality_agreement",False) is not True: blockers.append("confidentiality agreement is required")
    role=getattr(request,"requester_role",None)
    if role not in {"principal_investigator","research_manager","data_manager","analyst","collaborator"}: blockers.append("researcher role is not eligible")
    fields=getattr(request,"requested_fields",None)
    if not isinstance(fields,tuple) or not fields or any(not isinstance(x,str) or not x.strip() for x in fields):
        blockers.append("specific requested fields are required")
    return {"eligible_for_human_review":not blockers,"blockers":blockers,
            "decision":"human_review_required" if not blockers else "blocked",
            "automatic_data_release":False}

def public_repository_catalogue(assets):
    result=[]
    for asset in assets:
        if validate_repository_asset(asset) or asset.demo_record: continue
        if asset.sharing_mode=="open" and asset.classification in {"public","deidentified"}:
            result.append({"asset_id":asset.asset_id,"title":asset.title,"resource_type":asset.resource_type,
                           "licence":asset.licence,"url":asset.public_url,"evidence_state":asset.evidence_state})
    return result

def render_open_science_repository(st):
    st.title("Global Research Data Sharing, Open Science & Repository Hub")
    st.caption("Research World · repository and governed sharing preview")
    st.warning("Preview only. Do not upload participant data, clinical records, confidential manuscripts, identifiers or restricted datasets.")
    st.subheader("Open science repository")
    st.markdown("Catalogue datasets, code, protocols, materials, preprints and publications with resource metadata, licence, evidence status and HTTPS repository links.")
    st.subheader("Governed data sharing")
    st.markdown("Separate open, controlled and non-shareable resources. Check purpose-specific consent, ethics approval, data management plans, de-identification and disclosure risk before sharing.")
    st.subheader("Controlled access requests")
    st.markdown("Researchers can request specific fields and purposes. Identity, role, ethics and confidentiality checks lead only to human review; no automatic data release is enabled.")
    st.info("A repository listing is not proof that a dataset is safe, lawful or scientifically valid. Jurisdictional and institutional approval remains necessary.")
