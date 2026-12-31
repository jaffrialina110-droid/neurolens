"""International research partnership workflow preview."""
from __future__ import annotations
from dataclasses import dataclass
from datetime import date

PARTNER_TYPES={"university","research_institute","hospital","ngo","funder","industry","community_organization"}
PARTNERSHIP_STATES={"draft","due_diligence","proposed","under_negotiation","approved","active","paused","completed","declined","terminated"}
AGREEMENT_STATES={"draft","under_review","accepted","rejected","expired","withdrawn"}
REQUIRED_GOVERNANCE={"scope","roles","authorship","intellectual_property","funding","ethics","data_governance","publication","dispute_resolution","exit_terms"}

@dataclass(frozen=True)
class InstitutionProfile:
    institution_id:str
    name:str
    partner_type:str
    country_code:str
    website:str
    domains:tuple[str,...]
    contact_role:str=""
    verification_status:str="unverified"
    listing_consent:bool=False
    demo_record:bool=False

@dataclass(frozen=True)
class PartnershipProposal:
    proposal_id:str
    lead_institution_id:str
    partner_institution_ids:tuple[str,...]
    title:str
    objective:str
    research_domains:tuple[str,...]
    proposed_roles:tuple[str,...]
    funding_model:str
    governance_items:tuple[str,...]
    ethics_required:bool=True
    status:str="draft"
    created_on:str=""

@dataclass(frozen=True)
class PartnershipAgreement:
    agreement_id:str
    proposal_id:str
    version:int
    terms_summary:str
    status:str="draft"
    accepted_by:tuple[str,...]=()
    required_signatories:tuple[str,...]=()
    effective_date:str=""
    expiry_date:str=""

def validate_institution(item):
    if not isinstance(item,InstitutionProfile): return ["institution record is invalid"]
    errors=[]
    for field in ("institution_id","name","country_code","website"):
        value=getattr(item,field)
        if not isinstance(value,str) or not value.strip(): errors.append(field+" is required")
    if item.partner_type not in PARTNER_TYPES: errors.append("partner type is not supported")
    if len(item.country_code)!=2 or not item.country_code.isalpha(): errors.append("country code must be two letters")
    if not item.website.startswith("https://"): errors.append("institution website must use HTTPS")
    if item.verification_status not in {"unverified","in_review","verified","rejected","expired"}: errors.append("verification status is invalid")
    if not item.domains: errors.append("at least one research domain is required")
    return errors

def public_institutions(items):
    return tuple(x for x in items if not validate_institution(x) and x.listing_consent and x.verification_status=="verified" and not x.demo_record)

def search_institutions(items, country_code="", partner_type="", domain=""):
    results=[]
    for item in public_institutions(items):
        if country_code and item.country_code.upper()!=country_code.upper(): continue
        if partner_type and item.partner_type!=partner_type: continue
        if domain and domain.lower() not in {x.lower() for x in item.domains}: continue
        results.append(item)
    return tuple(sorted(results,key=lambda x:(x.country_code,x.name.lower())))

def validate_proposal(item, institution_ids):
    if not isinstance(item,PartnershipProposal): return ["proposal record is invalid"]
    errors=[]
    for field in ("proposal_id","lead_institution_id","title","objective","funding_model"):
        if not isinstance(getattr(item,field),str) or not getattr(item,field).strip(): errors.append(field+" is required")
    known=set(institution_ids)
    if item.lead_institution_id not in known: errors.append("lead institution must be known")
    if not item.partner_institution_ids: errors.append("at least one partner is required")
    if len(set(item.partner_institution_ids))!=len(item.partner_institution_ids): errors.append("partner institution IDs must be unique")
    if item.lead_institution_id in item.partner_institution_ids: errors.append("lead institution cannot also be listed as a partner")
    if any(x not in known for x in item.partner_institution_ids): errors.append("all partner institutions must be known")
    if not item.research_domains or not item.proposed_roles: errors.append("research domains and proposed roles are required")
    if item.status not in PARTNERSHIP_STATES: errors.append("partnership status is invalid")
    if item.created_on:
        try: date.fromisoformat(item.created_on)
        except (TypeError,ValueError): errors.append("created_on must be an ISO date")
    return errors

def governance_readiness(proposal):
    present=set(proposal.governance_items)
    missing=sorted(REQUIRED_GOVERNANCE-present)
    return {"ready_for_review":not missing and proposal.ethics_required is not None,"missing_items":missing,
            "ethics_review_required":bool(proposal.ethics_required),
            "note":"Checklist completion is not legal approval, ethics approval or institutional authorization."}

def validate_agreement(item, proposal_ids, institution_ids):
    if not isinstance(item,PartnershipAgreement): return ["agreement record is invalid"]
    errors=[]
    if not item.agreement_id.strip(): errors.append("agreement ID is required")
    if item.proposal_id not in set(proposal_ids): errors.append("known proposal is required")
    if type(item.version) is not int or item.version<1: errors.append("version must be a positive integer")
    if not item.terms_summary.strip(): errors.append("terms summary is required")
    if item.status not in AGREEMENT_STATES: errors.append("agreement status is invalid")
    if len(set(item.required_signatories))!=len(item.required_signatories): errors.append("required signatories must be unique")
    if any(x not in set(institution_ids) for x in item.required_signatories): errors.append("signatories must be known institutions")
    if not set(item.accepted_by).issubset(set(item.required_signatories)): errors.append("acceptances must be from required signatories")
    if item.status=="accepted" and (not item.required_signatories or set(item.accepted_by)!=set(item.required_signatories)):
        errors.append("all required signatories must accept before agreement is marked accepted")
    for field in ("effective_date","expiry_date"):
        value=getattr(item,field)
        if value:
            try: date.fromisoformat(value)
            except (TypeError,ValueError): errors.append(field+" must be an ISO date")
    if item.effective_date and item.expiry_date and _date_after(item.effective_date,item.expiry_date):
        errors.append("expiry date cannot precede effective date")
    return errors

def _date_after(first,second):
    return date.fromisoformat(first)>date.fromisoformat(second)

def render_partnership_hub(st):
    st.title("International Research Partnerships Hub")
    st.caption("Research World · institutional partnerships and collaboration agreements")
    st.warning("Governance preview only. No institutions are verified here, no legal agreement is executed, and no funding or data is transferred.")
    st.subheader("Institutional partner directory")
    st.markdown("Discover universities, research institutes, hospitals, NGOs, funders, industry and community organizations. Public listings require explicit consent and independent verification.")
    st.subheader("Partnership proposal workspace")
    st.markdown("Define the lead institution, partners, shared objectives, research domains, work packages, responsibilities, funding model and milestones.")
    st.subheader("Agreement and due diligence")
    st.markdown("Track institutional review, signatories, version history, authorship, intellectual property, conflicts of interest, ethics, data governance, publication, dispute resolution and exit terms.")
    st.subheader("Cross-border safeguards")
    st.markdown("Confirm local institutional authority, country-specific law, ethics review, data transfer rules, safeguarding and financial controls before any real collaboration.")
    st.metric("Live institutional integrations",0)
