"""Global research mentorship and career accelerator preview."""
from __future__ import annotations
from dataclasses import dataclass
from datetime import date

MENTOR_STATES={"pending_review","verified","suspended","rejected"}
REQUEST_STATES={"draft","submitted","under_review","matched","declined","withdrawn","completed"}
CAREER_STAGES={"student","graduate","early_career","mid_career","senior","career_transition"}
SUPPORT_TYPES={"research_methods","academic_writing","data_analysis","neuroscience","publication","grant_writing","career_planning","presentation","industry_transition"}
OPPORTUNITY_STATES={"draft","open","paused","closed","unverified"}

@dataclass(frozen=True)
class MentorProfile:
    mentor_id:str
    display_name:str
    country_code:str
    expertise:tuple[str,...]
    languages:tuple[str,...]
    support_types:tuple[str,...]
    career_stages:tuple[str,...]
    verification_status:str="pending_review"
    listing_consent:bool=False
    demo_record:bool=False
    availability_note:str=""

@dataclass(frozen=True)
class MentorshipRequest:
    request_id:str
    learner_id:str
    country_code:str
    career_stage:str
    research_interests:tuple[str,...]
    support_needed:tuple[str,...]
    preferred_languages:tuple[str,...]
    status:str="draft"
    consent_to_share:bool=False

@dataclass(frozen=True)
class CareerMilestone:
    milestone_id:str
    title:str
    target_date:str
    status:str="planned"
    evidence_note:str=""

@dataclass(frozen=True)
class CareerPlan:
    plan_id:str
    learner_id:str
    target_role:str
    current_stage:str
    milestones:tuple[CareerMilestone,...]
    review_status:str="draft"

@dataclass(frozen=True)
class ResearchOpportunity:
    opportunity_id:str
    title:str
    organization:str
    country_code:str
    opportunity_type:str
    source_url:str
    eligibility_summary:str
    deadline:str
    status:str="unverified"

def validate_mentor(profile):
    if not isinstance(profile,MentorProfile): return ["mentor profile is invalid"]
    errors=[]
    for field in ("mentor_id","display_name","country_code"):
        value=getattr(profile,field)
        if not isinstance(value,str) or not value.strip(): errors.append(field+" is required")
    if len(profile.country_code)!=2 or not profile.country_code.isalpha(): errors.append("country code must be two letters")
    if not profile.expertise or not profile.languages or not profile.support_types: errors.append("expertise, languages and support types are required")
    if any(x not in SUPPORT_TYPES for x in profile.support_types): errors.append("unsupported mentoring category")
    if any(x not in CAREER_STAGES for x in profile.career_stages): errors.append("career stage is invalid")
    if profile.verification_status not in MENTOR_STATES: errors.append("mentor verification status is invalid")
    return errors

def public_mentors(profiles):
    return tuple(x for x in profiles if not validate_mentor(x) and x.listing_consent and x.verification_status=="verified" and not x.demo_record)

def validate_request(request):
    if not isinstance(request,MentorshipRequest): return ["mentorship request is invalid"]
    errors=[]
    if not request.request_id.strip() or not request.learner_id.strip(): errors.append("request and learner IDs are required")
    if len(request.country_code)!=2 or not request.country_code.isalpha(): errors.append("country code must be two letters")
    if request.career_stage not in CAREER_STAGES: errors.append("career stage is invalid")
    if not request.research_interests or not request.support_needed or not request.preferred_languages: errors.append("interests, support needs and languages are required")
    if any(x not in SUPPORT_TYPES for x in request.support_needed): errors.append("support category is invalid")
    if request.status not in REQUEST_STATES: errors.append("request status is invalid")
    if request.status!="draft" and not request.consent_to_share: errors.append("explicit consent is required before sharing a request")
    return errors

def match_mentors(request,profiles):
    if validate_request(request): return ()
    matches=[]
    for mentor in public_mentors(profiles):
        expertise=sorted({x.lower() for x in request.research_interests}&{x.lower() for x in mentor.expertise})
        support=sorted(set(request.support_needed)&set(mentor.support_types))
        languages=sorted({x.lower() for x in request.preferred_languages}&{x.lower() for x in mentor.languages})
        stage=request.career_stage in mentor.career_stages
        if not expertise or not support or not languages: continue
        score=round(100*(len(expertise)+len(support)+len(languages)+int(stage))/4)
        matches.append({"mentor":mentor,"score":score,"matching_expertise":expertise,
                        "matching_support":support,"matching_languages":languages,"career_stage_match":stage})
    return tuple(sorted(matches,key=lambda x:(-x["score"],x["mentor"].display_name.lower())))

def validate_career_plan(plan):
    if not isinstance(plan,CareerPlan): return ["career plan is invalid"]
    errors=[]
    if not plan.plan_id.strip() or not plan.learner_id.strip() or not plan.target_role.strip(): errors.append("plan, learner and target role are required")
    if plan.current_stage not in CAREER_STAGES: errors.append("current career stage is invalid")
    if plan.review_status not in {"draft","in_review","approved","completed"}: errors.append("review status is invalid")
    ids=set()
    for milestone in plan.milestones:
        if not milestone.milestone_id.strip() or milestone.milestone_id in ids: errors.append("milestone IDs must be non-empty and unique")
        ids.add(milestone.milestone_id)
        if not milestone.title.strip(): errors.append("milestone title is required")
        try: date.fromisoformat(milestone.target_date)
        except (TypeError,ValueError): errors.append("milestone target date must be an ISO date")
        if milestone.status not in {"planned","in_progress","completed","blocked","cancelled"}: errors.append("milestone status is invalid")
    if plan.review_status=="completed" and (not plan.milestones or any(x.status!="completed" for x in plan.milestones)):
        errors.append("all milestones must be completed before closing a career plan")
    return errors

def validate_opportunity(item):
    if not isinstance(item,ResearchOpportunity): return ["research opportunity is invalid"]
    errors=[]
    for field in ("opportunity_id","title","organization","country_code","opportunity_type","source_url","eligibility_summary"):
        if not getattr(item,field).strip(): errors.append(field+" is required")
    if len(item.country_code)!=2 or not item.country_code.isalpha(): errors.append("country code must be two letters")
    if not item.source_url.startswith("https://"): errors.append("source URL must use HTTPS")
    try: date.fromisoformat(item.deadline)
    except (TypeError,ValueError): errors.append("deadline must be an ISO date")
    if item.status not in OPPORTUNITY_STATES: errors.append("opportunity status is invalid")
    return errors

def public_opportunities(items):
    return tuple(x for x in items if not validate_opportunity(x) and x.status=="open")

def render_career_accelerator(st):
    st.title("Global Research Mentorship & Career Accelerator")
    st.caption("Professional World · mentorship, research experience and career growth")
    st.warning("Preview only. No real mentors, internships, job placements, background checks or external opportunity feeds are connected.")
    st.subheader("Mentor matching")
    st.markdown("Match opted-in, human-verified mentor profiles by research expertise, support area, language and career stage. Matching is a discovery aid, not a guarantee of mentor availability or suitability.")
    st.subheader("Career development plans")
    st.markdown("Create a pathway with milestones for research methods, data analysis, writing, presentations, publications and grant development.")
    st.subheader("Research experience opportunities")
    st.markdown("Track internships, research assistant opportunities, project placements and fellowships using official source links and transparent eligibility summaries.")
    st.subheader("Portfolio and evidence")
    st.markdown("Collect approved project summaries, training credentials, presentations and publications. Never fabricate experience, authorship or qualifications.")
    st.subheader("Mentorship safeguards")
    st.markdown("Set scope, duration, expectations, communication boundaries, conflict-of-interest disclosures and reporting routes. Mentorship is not clinical care or guaranteed employment.")
    st.metric("Live mentor and opportunity integrations",0)
