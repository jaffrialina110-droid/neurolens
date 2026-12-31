"""Global Research Innovation & Startup Incubator preview."""
from __future__ import annotations
from dataclasses import dataclass
from datetime import date
from urllib.parse import urlparse

PROJECT_STATES={"idea","discovery","prototype","pilot","validation","incubating","graduated","paused","closed"}
DOMAINS={"cognitive_neuroscience","mental_health","addiction_recovery","brain_health","neurotechnology","digital_health","education","ai_research","other"}
TEAM_ROLES={"founder","research_lead","technical_lead","clinical_advisor","product_lead","designer","data_scientist","community_lead"}
IP_OPTIONS={"founder_owned","joint_ownership","institution_owned","open_source","to_be_agreed"}
MILESTONE_STATES={"planned","in_progress","completed","blocked","cancelled"}
FUNDING_STATES={"draft","under_review","eligible_pending_verification","approved","declined","withdrawn"}
RISK_CATEGORIES={"privacy","clinical_safety","research_ethics","security","bias_fairness","regulatory","intellectual_property","financial"}

@dataclass(frozen=True)
class InnovationProject:
    project_id:str
    title:str
    summary:str
    domain:str
    country_code:str
    stage:str="idea"
    founder_id:str=""
    listing_consent:bool=False
    demo_record:bool=False
    problem_statement:str=""
    intended_users:str=""
    evidence_summary:str=""
    source_url:str=""

@dataclass(frozen=True)
class TeamMember:
    member_id:str
    display_name:str
    role:str
    contribution_scope:str
    accepted:bool=False
    demo_record:bool=False

@dataclass(frozen=True)
class InnovationMilestone:
    milestone_id:str
    title:str
    target_date:str
    status:str="planned"
    success_criteria:str=""

@dataclass(frozen=True)
class RiskEntry:
    risk_id:str
    category:str
    description:str
    mitigation:str
    owner_id:str
    status:str="open"

@dataclass(frozen=True)
class FundingApplication:
    application_id:str
    project_id:str
    funder_name:str
    amount_minor:int
    currency:str
    deadline:str
    eligibility_summary:str
    source_url:str
    status:str="draft"

def _https(url):
    try:
        p=urlparse(url)
        return p.scheme=="https" and bool(p.netloc)
    except (TypeError,ValueError): return False

def validate_project(project):
    if not isinstance(project,InnovationProject): return ["project record is invalid"]
    errors=[]
    for field in ("project_id","title","summary","founder_id","problem_statement","intended_users"):
        if not isinstance(getattr(project,field),str) or not getattr(project,field).strip(): errors.append(field+" is required")
    if project.domain not in DOMAINS: errors.append("innovation domain is invalid")
    if project.stage not in PROJECT_STATES: errors.append("project stage is invalid")
    if not isinstance(project.country_code,str) or len(project.country_code)!=2 or not project.country_code.isalpha(): errors.append("country code must be two letters")
    if project.source_url and not _https(project.source_url): errors.append("source URL must use HTTPS")
    return errors

def discoverable_projects(projects):
    return tuple(p for p in projects if not validate_project(p) and p.listing_consent and not p.demo_record and p.stage not in {"closed","paused"})

def validate_team_member(member):
    if not isinstance(member,TeamMember): return ["team member record is invalid"]
    errors=[]
    if not member.member_id.strip() or not member.display_name.strip() or not member.contribution_scope.strip(): errors.append("member identity and contribution scope are required")
    if member.role not in TEAM_ROLES: errors.append("team role is invalid")
    return errors

def accepted_team_members(members):
    return tuple(m for m in members if not validate_team_member(m) and m.accepted and not m.demo_record)

def validate_milestones(milestones):
    errors=[]; ids=set()
    for m in milestones:
        if not isinstance(m,InnovationMilestone): errors.append("milestone record is invalid"); continue
        if not m.milestone_id.strip() or m.milestone_id in ids: errors.append("milestone IDs must be unique and non-empty")
        ids.add(m.milestone_id)
        if not m.title.strip() or not m.success_criteria.strip(): errors.append("milestone title and success criteria are required")
        try: date.fromisoformat(m.target_date)
        except (TypeError,ValueError): errors.append("milestone date must be an ISO date")
        if m.status not in MILESTONE_STATES: errors.append("milestone status is invalid")
    return errors

def validate_risk(risk):
    if not isinstance(risk,RiskEntry): return ["risk record is invalid"]
    errors=[]
    if not risk.risk_id.strip() or not risk.description.strip() or not risk.mitigation.strip() or not risk.owner_id.strip(): errors.append("risk ID, description, mitigation and owner are required")
    if risk.category not in RISK_CATEGORIES: errors.append("risk category is invalid")
    if risk.status not in {"open","mitigating","accepted","closed"}: errors.append("risk status is invalid")
    return errors

def validate_funding_application(item):
    if not isinstance(item,FundingApplication): return ["funding application is invalid"]
    errors=[]
    for field in ("application_id","project_id","funder_name","currency","eligibility_summary"):
        if not isinstance(getattr(item,field),str) or not getattr(item,field).strip(): errors.append(field+" is required")
    if not isinstance(item.amount_minor,int) or isinstance(item.amount_minor,bool) or item.amount_minor<=0: errors.append("funding amount must be positive integer minor units")
    if len(item.currency)!=3 or not item.currency.isalpha(): errors.append("currency must be a three-letter ISO code")
    try: date.fromisoformat(item.deadline)
    except (TypeError,ValueError): errors.append("deadline must be an ISO date")
    if not _https(item.source_url): errors.append("funder source must use HTTPS")
    if item.status not in FUNDING_STATES: errors.append("funding status is invalid")
    return errors

def incubation_readiness(project,team,milestones,risks,ip_policy):
    blockers=[]
    blockers.extend(validate_project(project))
    if not accepted_team_members(team): blockers.append("at least one accepted, non-demo team member is required")
    blockers.extend(validate_milestones(milestones))
    if not risks: blockers.append("document project risks and mitigations")
    for risk in risks: blockers.extend(validate_risk(risk))
    if ip_policy not in IP_OPTIONS: blockers.append("agree or explicitly mark the IP approach as to be agreed")
    return {"ready_for_internal_review":not blockers,"blockers":tuple(blockers),
            "note":"Readiness is an internal checklist, not investment, ethics, clinical, legal or regulatory approval."}

def render_innovation_incubator(st):
    st.title("Global Research Innovation & Startup Incubator")
    st.caption("Research World · turn responsibly developed ideas into testable innovations")
    st.warning("Preview only. No real investors, grants, startup incorporation, clinical trials, product certification or live funding connections.")
    st.subheader("Innovation pipeline")
    st.markdown("Idea → problem discovery → evidence review → prototype → pilot → validation → incubation → graduation.")
    st.subheader("Research-to-product projects")
    st.markdown("Explore cognitive neuroscience, mental health, addiction recovery, neurotechnology, digital health, education and AI research.")
    st.subheader("Global founding teams")
    st.markdown("Define founder, research, technical, clinical advisory, product, design and data roles with explicit contribution scopes and acceptance.")
    st.subheader("Prototype and milestone tracker")
    st.markdown("Set dated milestones and measurable success criteria. Separate a prototype demonstration from validated effectiveness.")
    st.subheader("Safety, ethics and risk register")
    st.markdown("Track privacy, clinical safety, research ethics, security, bias, regulatory and intellectual-property risks with named owners and mitigations.")
    st.subheader("Funding and IP readiness")
    st.markdown("Record official funding sources, eligibility, deadlines, currency and founder/team IP agreements. No funding eligibility or investment outcome is guaranteed.")
    st.metric("Live incubator and investor integrations",0)
