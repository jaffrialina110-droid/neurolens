"""International research team workspace and contribution tracking preview."""
from __future__ import annotations
from dataclasses import dataclass
from datetime import datetime, timezone

PROJECT_STATES={"draft","open","active","paused","completed","closed"}
TASK_STATES={"backlog","assigned","in_progress","in_review","completed","blocked"}
ROLES={"principal_investigator","research_manager","data_manager","analyst","collaborator"}
CONTRIBUTION_TYPES={"literature_review","protocol_design","data_collection","data_curation","analysis","visualization","writing","review","coordination"}

@dataclass(frozen=True)
class ResearchTeamMember:
    member_id:str
    display_name:str
    role:str
    identity_verified:bool
    project_consent:bool
    active:bool=True
    demo_record:bool=False

@dataclass(frozen=True)
class TeamProject:
    project_id:str
    title:str
    owner_id:str
    country_codes:tuple
    research_domain:str
    status:str
    ethics_status:str
    data_management_plan:bool
    member_ids:tuple
    demo_record:bool=False

@dataclass(frozen=True)
class ResearchTask:
    task_id:str
    project_id:str
    title:str
    assignee_id:str
    assigned_by:str
    due_date:str
    status:str="assigned"
    required_role:str="collaborator"
    demo_record:bool=False

@dataclass(frozen=True)
class ContributionRecord:
    contribution_id:str
    project_id:str
    member_id:str
    contribution_type:str
    description:str
    evidence_reference:str
    confirmed_by_contributor:bool
    public_display_consent:bool=False
    demo_record:bool=False

def validate_team_member(member):
    errors=[]
    if not isinstance(member,ResearchTeamMember): return ["team member is invalid"]
    for f in ("member_id","display_name"):
        if not isinstance(getattr(member,f),str) or not getattr(member,f).strip(): errors.append(f+" is required")
    if member.role not in ROLES: errors.append("role is invalid")
    if type(member.identity_verified) is not bool or type(member.project_consent) is not bool or type(member.active) is not bool or type(member.demo_record) is not bool: errors.append("member flags must be boolean")
    return errors

def validate_team_project(project):
    if not isinstance(project,TeamProject): return ["project is invalid"]
    errors=[]
    for f in ("project_id","title","owner_id","research_domain"):
        v=getattr(project,f)
        if not isinstance(v,str) or not v.strip(): errors.append(f+" is required")
    if project.status not in PROJECT_STATES: errors.append("project status is invalid")
    if project.ethics_status not in {"not_applicable","pending","approved","not_approved"}: errors.append("ethics status is invalid")
    if not isinstance(project.country_codes,tuple) or not project.country_codes or any(not isinstance(c,str) or len(c)!=2 or not c.isalpha() or c!=c.upper() for c in project.country_codes): errors.append("country codes must be ISO-style two-letter uppercase codes")
    if not isinstance(project.member_ids,tuple) or len(set(project.member_ids))!=len(project.member_ids): errors.append("member IDs must be a unique tuple")
    if type(project.data_management_plan) is not bool or type(project.demo_record) is not bool: errors.append("project flags must be boolean")
    if project.status in {"open","active"} and project.ethics_status not in {"approved","not_applicable"}: errors.append("applicable ethics approval is required before opening or activating project")
    if project.status in {"open","active"} and not project.data_management_plan: errors.append("data management plan is required before opening or activating project")
    return errors

def validate_task(task,project,members):
    errors=[]
    if not isinstance(task,ResearchTask): return ["task is invalid"]
    if not isinstance(project,TeamProject) or validate_team_project(project): errors.append("project must be valid")
    for f in ("task_id","project_id","title","assignee_id","assigned_by","due_date"):
        v=getattr(task,f)
        if not isinstance(v,str) or not v.strip(): errors.append(f+" is required")
    if task.status not in TASK_STATES: errors.append("task status is invalid")
    if task.required_role not in ROLES: errors.append("required role is invalid")
    if isinstance(project,TeamProject):
        if task.project_id!=project.project_id: errors.append("task project does not match")
        if task.assignee_id not in project.member_ids: errors.append("assignee is not a project member")
        if task.assigned_by!=project.owner_id and task.assigned_by not in project.member_ids: errors.append("assigner is not a project member")
    member_map={m.member_id:m for m in members if isinstance(m,ResearchTeamMember)}
    assignee=member_map.get(task.assignee_id)
    if assignee is None or validate_team_member(assignee): errors.append("assignee profile is invalid")
    elif not assignee.active or not assignee.identity_verified or not assignee.project_consent: errors.append("assignee must be active, identity-verified and have project consent")
    elif assignee.role!=task.required_role and assignee.role!="principal_investigator": errors.append("assignee role does not meet task requirement")
    if type(task.demo_record) is not bool: errors.append("demo_record must be boolean")
    return errors

def validate_contribution(record,project,members):
    errors=[]
    if not isinstance(record,ContributionRecord): return ["contribution record is invalid"]
    for f in ("contribution_id","project_id","member_id","description"):
        v=getattr(record,f)
        if not isinstance(v,str) or not v.strip(): errors.append(f+" is required")
    if record.contribution_type not in CONTRIBUTION_TYPES: errors.append("contribution type is invalid")
    if not isinstance(record.evidence_reference,str) or not record.evidence_reference.strip(): errors.append("evidence reference is required")
    if record.confirmed_by_contributor is not True: errors.append("contributor confirmation is required")
    if type(record.public_display_consent) is not bool or type(record.demo_record) is not bool: errors.append("contribution flags must be boolean")
    if isinstance(project,TeamProject) and record.project_id==project.project_id and record.member_id not in project.member_ids: errors.append("contributor is not a project member")
    member_map={m.member_id:m for m in members if isinstance(m,ResearchTeamMember)}
    member=member_map.get(record.member_id)
    if member is None or not member.active or not member.project_consent: errors.append("active project-consenting member is required")
    return errors

def project_workspace_summary(project,tasks,contributions):
    if not isinstance(project,TeamProject) or validate_team_project(project):
        return {"valid":False,"error":"project metadata or governance is invalid"}
    scoped_tasks=[t for t in tasks if isinstance(t,ResearchTask) and t.project_id==project.project_id and not t.demo_record]
    scoped_contributions=[c for c in contributions if isinstance(c,ContributionRecord) and c.project_id==project.project_id and not c.demo_record]
    return {"valid":True,"project_id":project.project_id,"status":project.status,
            "member_count":len(project.member_ids),"task_count":len(scoped_tasks),
            "tasks_by_status":{s:sum(t.status==s for t in scoped_tasks) for s in sorted(TASK_STATES)},
            "contribution_count":len(scoped_contributions),
            "public_contribution_count":sum(c.public_display_consent and c.confirmed_by_contributor for c in scoped_contributions),
            "note":"Contribution counts are not a measure of research quality, authorship entitlement or individual performance."}

def render_research_team_workspace(st):
    st.title("Global Research Collaboration Projects & Team Workspace")
    st.caption("Research World · international team coordination preview")
    st.warning("Preview only. Do not enter participant data, confidential manuscripts, private contact details or unapproved research records.")
    st.subheader("International research projects")
    st.markdown("Organize cross-country teams, research domains, project status, ethics readiness and data-management plans.")
    st.subheader("Team roles and task assignments")
    st.markdown("Track identity-verified, consented project members and assign role-appropriate tasks with due dates and review states.")
    st.subheader("Research contributions")
    st.markdown("Record contributor-confirmed literature, protocol, data, analysis, visualization, writing and review contributions. Public display requires separate opt-in.")
    st.info("This workspace does not determine authorship, evaluate staff performance or replace institutional agreements, ethics approval or secure project systems.")
