"""International research funding opportunity discovery preview."""
from __future__ import annotations
from dataclasses import dataclass
from datetime import date

OPPORTUNITY_STATES={"open","upcoming","closed","paused","unverified"}
APPLICATION_STATES={"watching","eligibility_check","drafting","submitted","shortlisted","awarded","declined","withdrawn"}

@dataclass(frozen=True)
class FundingOpportunity:
    opportunity_id:str
    title:str
    funder:str
    source_url:str
    country_codes:tuple[str,...]
    eligible_applicant_types:tuple[str,...]
    research_domains:tuple[str,...]
    deadline:str
    currency:str
    amount_min_minor_units:int|None=None
    amount_max_minor_units:int|None=None
    status:str="unverified"
    verified_on:str=""

@dataclass(frozen=True)
class ApplicantProfile:
    country_code:str
    applicant_type:str
    research_domains:tuple[str,...]
    career_stage:str=""

@dataclass(frozen=True)
class OpportunityApplication:
    opportunity_id:str
    applicant_id:str
    status:str="watching"
    internal_deadline:str=""
    notes:str=""

def _valid_date(value):
    try: date.fromisoformat(value); return True
    except (TypeError,ValueError): return False

def validate_opportunity(item):
    if not isinstance(item,FundingOpportunity): return ["opportunity record is invalid"]
    errors=[]
    for field in ("opportunity_id","title","funder","source_url","currency"):
        value=getattr(item,field)
        if not isinstance(value,str) or not value.strip(): errors.append(field+" is required")
    if not item.source_url.startswith("https://"): errors.append("source URL must use HTTPS")
    if not item.country_codes or any(not isinstance(x,str) or len(x)!=2 or not x.isalpha() for x in item.country_codes):
        errors.append("country codes must be two-letter codes")
    if not item.eligible_applicant_types: errors.append("eligible applicant types are required")
    if not item.research_domains: errors.append("research domains are required")
    if not _valid_date(item.deadline): errors.append("deadline must be an ISO date")
    for field in ("amount_min_minor_units","amount_max_minor_units"):
        value=getattr(item,field)
        if value is not None and (type(value) is not int or value<0): errors.append(field+" must be non-negative integer minor units")
    if item.amount_min_minor_units is not None and item.amount_max_minor_units is not None and item.amount_min_minor_units>item.amount_max_minor_units:
        errors.append("minimum amount cannot exceed maximum amount")
    if item.status not in OPPORTUNITY_STATES: errors.append("opportunity status is not recognized")
    if item.verified_on and not _valid_date(item.verified_on): errors.append("verification date must be an ISO date")
    return errors

def eligibility_match(opportunity,applicant):
    if validate_opportunity(opportunity): return {"eligible":False,"reasons":["invalid opportunity record"],"match_score":0}
    if not isinstance(applicant,ApplicantProfile): return {"eligible":False,"reasons":["applicant profile is invalid"],"match_score":0}
    reasons=[]
    country=applicant.country_code.upper() in {x.upper() for x in opportunity.country_codes}
    applicant_type=applicant.applicant_type in opportunity.eligible_applicant_types
    domains=sorted(set(x.lower() for x in applicant.research_domains)&set(x.lower() for x in opportunity.research_domains))
    if not country: reasons.append("applicant country is not listed as eligible")
    if not applicant_type: reasons.append("applicant type is not listed as eligible")
    if not domains: reasons.append("no matching research domain")
    if opportunity.status!="open": reasons.append("opportunity is not currently marked open")
    if opportunity.status=="unverified": reasons.append("funder details and eligibility require source verification")
    return {"eligible":country and applicant_type and bool(domains) and opportunity.status=="open",
            "reasons":reasons,"matching_domains":domains,
            "match_score":round(100*(int(country)+int(applicant_type)+int(bool(domains)))/3)}

def search_opportunities(opportunities,query="",country_code="",domain="",status=""):
    output=[]
    for item in opportunities:
        if validate_opportunity(item): continue
        haystack=(item.title+" "+item.funder+" "+" ".join(item.research_domains)).lower()
        if query.lower() not in haystack: continue
        if country_code and country_code.upper() not in {x.upper() for x in item.country_codes}: continue
        if domain and domain.lower() not in {x.lower() for x in item.research_domains}: continue
        if status and item.status!=status: continue
        output.append(item)
    return sorted(output,key=lambda x:(x.deadline,x.funder.lower()))

def validate_application(item,opportunity_ids):
    if not isinstance(item,OpportunityApplication): return ["application record is invalid"]
    errors=[]
    if not item.opportunity_id or item.opportunity_id not in set(opportunity_ids): errors.append("known opportunity is required")
    if not item.applicant_id.strip(): errors.append("applicant ID is required")
    if item.status not in APPLICATION_STATES: errors.append("application status is not recognized")
    if item.internal_deadline and not _valid_date(item.internal_deadline): errors.append("internal deadline must be an ISO date")
    return errors

def deadline_status(opportunity,today=None):
    if validate_opportunity(opportunity): return "invalid"
    today=today or date.today()
    due=date.fromisoformat(opportunity.deadline)
    if opportunity.status=="closed" or due<today: return "closed"
    if due==today: return "due_today"
    return "upcoming"

def render_funding_discovery(st):
    st.title("International Grant Discovery & Funding Marketplace")
    st.caption("Research World · discover opportunities and track applications")
    st.warning("Preview directory only. No live funder feeds, eligibility guarantees, grant submissions or funding transfers are connected.")
    st.subheader("Opportunity discovery")
    st.markdown("Search by funder, country, research domain, applicant type and deadline. Every listing should link to the original funder notice and show when its details were last verified.")
    st.subheader("Eligibility matching")
    st.markdown("Compare published country, institution/applicant type and research-domain criteria with a researcher profile. A match is a screening aid, not a funder decision or guarantee of eligibility.")
    st.subheader("Application tracker")
    st.markdown("Track watching → eligibility check → drafting → submitted → shortlisted / awarded / declined / withdrawn. Set an internal deadline before the funder's official deadline.")
    st.subheader("Trust and safety")
    st.markdown("Do not publish fabricated grant opportunities. Mark unverified records clearly, retain source links, record verification dates, and require a human to review the original funder rules.")
    st.metric("Connected live funder feeds",0)
